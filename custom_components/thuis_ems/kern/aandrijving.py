"""Uitvoering van opdrachten aan de omvormer (doel 15, 16, 20).

Eigenschappen waar dit bestand op rekent, gemeten aan één Solis S6-EH3P10K-H-ZP via solis_modbus:
- een RC-opdracht vervalt 278-323 s na inschakelen; alleen uit en weer aan verlengt haar;
- de HA-schakelaar blijft dan 'aan' staan: de stand van de schakelaar bewijst geen uitvoering;
- de batterij volgt na ongeveer 8 s; het gemeten vermogen komt gemiddeld elke 17 s binnen;
- een geschreven vermogen wordt na 0,3 tot 14,8 s bevestigd en kan verloren gaan. Daarom wordt het
  teruggelezen vermogen gecontroleerd.
Dit bestand voert niets uit: het geeft acties terug die de koppeling (of de simulatie) uitvoert.
"""
from collections import deque

LADEN, ONTLADEN = "laden", "ontladen"
NUL_W = 100      # W, daaronder geldt de batterij als stil
VERTRAGING = 8.0
ECHO = 12.0      # s waarin de teruggelezen schakelaar nog kan achterlopen
ECHO_W = 15.0    # s waarin het teruggelezen vermogen nog kan achterlopen


class Aandrijving:
    UIT = (("schakel", LADEN, False), ("schakel", ONTLADEN, False), ("vermogen", LADEN, 0), ("vermogen", ONTLADEN, 0))

    def __init__(self, inst):
        self.i = inst
        self.begin()

    def begin(self):
        """Onbekende uitgangstoestand: eerst nul en 'uit' laten bevestigen."""
        self.fase = "stopt"          # uit / aan / herstart / stopt
        self.richting = None
        self.w = 0
        self.sinds = None            # moment van laatste inschakeling
        self.wissel = None           # moment van laatste eigen schakelactie
        self.stop_t = None
        self.herhaal_t = None
        self.goed_t = None
        self.bevestigd_t = None      # laatste meting die een opdracht van minstens 200 W bevestigt
        self.pogingen = 0
        self.pauze_tot = 0.0
        self.hist = deque(maxlen=400)
        self.teller = dict(starts=0, stops=0, wissels=0, herstarts=0, weggevallen=0, vreemd=0, herhaald=0, herschreven=0)
        self.laatste_richting = None
        self.melding = {}
        self.terug = False
        self.schrijf_t = 0.0         # moment waarop het vermogen het laatst is geschreven
        self.herschreven = 0         # keer op rij dat de omvormer een ander vermogen teruggaf
        self.te_hoog_t = None        # sinds wanneer de omvormer op meer vermogen staat dan gevraagd

    # ---- model van het werkelijke vermogen ----
    def _noteer(self, t):
        x = 0 if self.fase in ("uit", "stopt", "herstart") or not self.richting else self.w
        self.hist.append((t, x if self.richting == LADEN else -x))

    def model(self, t):
        """Verwacht batterijvermogen (W DC, + is laden) op tijdstip t."""
        for a, x in reversed(self.hist):
            if a <= t - VERTRAGING:
                return x
        return 0.0

    def verwacht(self, t, gemeten):
        """Beste schatting op tijdstip t en of de meting van het model afwijkt. gemeten = (W, t) of None."""
        if not self.hist:
            return (gemeten[0], False) if gemeten else (0.0, True)
        m = self.model(t)
        if gemeten:
            v, tm = gemeten
            band = [x for a, x in self.hist if tm - 22 <= a <= tm] + [self.model(tm - 14), self.model(tm)]
            tol = max(self.i.tolerantie_w, .06 * max(abs(x) for x in band))
            if not min(band) - tol <= v <= max(band) + tol:
                return v, True
        return m, False

    def onrust(self, t):
        """Tijdens en kort na een herstart is de P1-meting niet aan een batterijvermogen te koppelen."""
        return self.fase == "herstart" or (self.terug and self.sinds is not None and t < self.sinds + self.i.herstart_rust_s)

    # ---- sturen ----
    def _aan(self, nu, uit, opnieuw=False):
        uit += [("vermogen", self.richting, self.w), ("schakel", self.richting, True)]
        self.fase, self.sinds, self.wissel, self.schrijf_t = "aan", nu, nu, nu
        self.terug = opnieuw
        if not opnieuw:
            self.teller["starts"] += 1
            if self.laatste_richting and self.laatste_richting != self.richting:
                self.teller["wissels"] += 1
            self.laatste_richting = self.richting
            self.goed_t = None
        self._noteer(nu)

    def _uit(self, nu, uit, fase):
        uit.append(("schakel", self.richting, False))
        self.fase, self.wissel = fase, nu
        self._noteer(nu)

    def stop(self, nu, uit):
        """Beide richtingen uit en beide vermogens op 0; de schakelaars worden herhaald tot de terugmelding klopt.
        Het vermogen op 0 is het vangnet als een schakelaar niet reageert."""
        if self.fase in ("aan", "herstart"):
            self.teller["stops"] += 1
        uit += self.UIT
        self.herschreven, self.te_hoog_t = 0, None
        self.fase, self.stop_t, self.wissel, self.herhaal_t = "stopt", nu, nu, nu
        self.w = 0
        self._noteer(nu)

    def tik(self, nu, richting, w, accu, schakel, volhouden=False, ingesteld=None):
        """richting None = stoppen. w = W DC. accu = (W, t) gemeten. schakel = {laden: (bool, t), ontladen: ...}.
        volhouden = gepland netladen: herhalen zolang het plan geldig is.
        ingesteld = {laden: (W, t), ontladen: ...}: vermogen dat de omvormer teruggeeft, of None als het onbekend is."""
        i, uit = self.i, []
        self.melding = {}
        w = int(round(max(0, w)))
        s = {r: (schakel.get(r) or (None, 0)) for r in (LADEN, ONTLADEN)}
        echo_voorbij = self.wissel is None or nu - self.wissel > ECHO
        vers = {r: s[r][0] if s[r][0] is not None and (self.wissel is None or s[r][1] > self.wissel) else None for r in s}

        if self.fase == "stopt":
            if self.stop_t is None:
                self.stop(nu, uit)
                return uit
            uitgelezen = all(s[r][0] is False for r in s)
            nul = accu is not None and accu[1] > self.stop_t + 3 and abs(accu[0]) < NUL_W
            loopt_door = accu is not None and accu[1] > self.stop_t + 15 and not nul
            if uitgelezen and nul:
                self.fase, self.stop_t = "uit", None
            elif uitgelezen and richting and richting == self.laatste_richting and nu - self.stop_t >= 3 \
                    and nu >= self.pauze_tot:
                self.fase = "uit"     # zelfde richting: geen nulbevestiging nodig
            else:
                duur = nu - self.stop_t
                if (loopt_door or any(s[r][0] for r in s)) and nu - self.herhaal_t >= (10 if duur < i.bevestig_s else 30):
                    # schakelaar staat nog aan, of leest 'uit' terwijl de batterij doorloopt: alles opnieuw schrijven
                    uit += self.UIT
                    self.herhaal_t = nu
                    self.teller["herhaald"] += 1
                if duur > i.bevestig_s:
                    self.melding["stop_onbevestigd"] = f"stop na {duur:.0f} s niet bevestigd"
                return uit

        if self.fase == "uit":
            if any(s[r][0] for r in s) and echo_voorbij:
                self.teller["vreemd"] += 1
                self.melding["vreemde_opdracht"] = "RC-schakelaar staat aan zonder opdracht van dit EMS"
                self.stop(nu, uit)
                return uit
            if richting and nu >= self.pauze_tot:
                self.richting, self.w = richting, w
                self._aan(nu, uit)
            elif richting:
                self.melding["pauze"] = f"nieuwe poging over {self.pauze_tot - nu:.0f} s"
            return uit

        if richting != self.richting:
            self.stop(nu, uit)
            return uit

        if self.fase == "herstart":
            self.w = w
            if nu - self.wissel >= 2:
                self._aan(nu, uit, True)
            return uit

        # fase aan
        ander = ONTLADEN if self.richting == LADEN else LADEN
        if s[ander][0] and echo_voorbij:
            self.teller["vreemd"] += 1
            self.melding["vreemde_opdracht"] = "tegengestelde RC-schakelaar staat aan"
            self.stop(nu, uit)
            return uit
        if vers[self.richting] is False and echo_voorbij:
            self.teller["weggevallen"] += 1
            self.melding["weggevallen"] = "RC-schakelaar viel uit en is opnieuw aangezet"
            self.w = w
            self._aan(nu, uit, True)
            return uit
        if w != self.w:
            omlaag = w < self.w
            if abs(w - self.w) >= (20 if omlaag else max(30, .01 * self.w)) or w == 0:
                self.w, self.schrijf_t = w, nu
                uit.append(("vermogen", self.richting, w))
                self._noteer(nu)
        # teruggelezen vermogen controleren: een verloren verlaging mag niet blijven staan
        x = (ingesteld or {}).get(self.richting)
        if x and x[0] is not None:
            # hoogste opdracht van de laatste 15 s: zo lang kan de terugmelding achterlopen, ook als de opdracht steeds wijzigt
            hoogst = max([abs(v) for a, v in self.hist if a > nu - ECHO_W] + [next((abs(v) for a, v in reversed(self.hist) if a <= nu - ECHO_W), 0), self.w])
            if x[0] > hoogst + i.stap_w / 2:
                self.te_hoog_t = self.te_hoog_t or nu
            elif x[1] > self.schrijf_t + 5:         # vernieuwd na het schrijven; eerder kan het nog de eigen invoer zijn
                self.te_hoog_t = None
                if abs(x[0] - self.w) <= i.stap_w / 2:
                    self.herschreven = 0
            if self.te_hoog_t and accu and accu[1] > self.te_hoog_t and abs(accu[0]) <= hoogst + max(i.tolerantie_w, .06 * hoogst):
                self.te_hoog_t = None               # de batterij zelf levert niet te veel; dan was de terugmelding achterhaald
            if self.te_hoog_t and nu - self.te_hoog_t >= i.te_hoog_s:
                # te veel vermogen en niet bij te sturen: stoppen, ook bij gepland netladen
                self.pauze_tot = nu + i.pauze_s
                self.melding["uitgeput"] = f"omvormer bleef op {x[0]:.0f} W staan bij een opdracht van {self.w} W; pauze {i.pauze_s:.0f} s"
                self.stop(nu, uit)
                return uit
            if abs(x[0] - self.w) > i.stap_w / 2 and nu - self.schrijf_t >= ECHO_W:
                self.herschreven += 1
                self.teller["herschreven"] += 1
                self.melding["ander_vermogen"] = f"omvormer staat op {x[0]:.0f} W, opdracht is {self.w} W, poging {self.herschreven}"
                self.schrijf_t = nu
                uit.append(("vermogen", self.richting, self.w))
        # uitvoering controleren
        teken = 1 if self.richting == LADEN else -1
        eis = min([abs(x) for a, x in self.hist if a >= nu - 40] + [self.w])
        if accu and accu[1] > self.sinds + 5 and (accu[0] * teken > max(60, .1 * eis) or eis < 200):
            self.goed_t = accu[1]
            if eis >= 200:
                self.pogingen, self.bevestigd_t = 0, accu[1]
        sinds_goed = nu - max(self.sinds, self.goed_t or 0)
        if eis >= 200 and sinds_goed > i.stilstand_s and accu and accu[1] > self.sinds + 5:
            self.pogingen += 1
            self.melding["geen_vermogen"] = f"opdracht {self.w} W, gemeten {accu[0]:.0f} W, poging {self.pogingen}"
            if self.pogingen > i.pogingen and not volhouden:
                self.pauze_tot = nu + i.pauze_s
                self.pogingen = 0
                self.melding["uitgeput"] = f"{i.pogingen} pogingen zonder vermogen; pauze {i.pauze_s:.0f} s"
                self.stop(nu, uit)
                return uit
            self.teller["herstarts"] += 1
            self._uit(nu, uit, "herstart")
            return uit
        if nu - self.sinds >= i.herstart_s:
            self.teller["herstarts"] += 1
            self._uit(nu, uit, "herstart")
        return uit

    def status(self):
        return dict(fase=self.fase, richting=self.richting if self.fase in ("aan", "herstart") else None,
                    ingesteld_w=self.w if self.fase in ("aan", "herstart") else 0, aan_sinds=self.sinds,
                    bevestigd=self.bevestigd_t, pogingen=self.pogingen, tellers=dict(self.teller))
