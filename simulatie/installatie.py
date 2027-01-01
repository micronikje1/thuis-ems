"""Nagebootste woning, batterij en omvormer in stappen van 1 seconde.

Gedrag naar metingen aan één Zonneplan Nexus (Solis S6-EH3P10K-H-ZP via solis_modbus):
- opdracht werkt na 3-9 s; het RC-commando vervalt 278-323 s na inschakelen, de schakelaar blijft dan 'aan';
- alleen uit -> aan verlengt; vermogen in stappen van 10 W; RC geldt aan de DC-kant;
- terugmelding elke 10-34 s (mediaan 17 s); laadstand als heel getal; P1 elke 10 s, stroom afgekapt op hele ampères;
- het geschreven vermogen is direct zichtbaar en wordt bij de volgende terugmelding vervangen door het echte register;
- rustverlies 40 W (instelbaar); laadstroomgrens van het BMS bij hoge laadstand; zonder RC-opdracht staat de batterij stil.
Dit is een model. Het bewijst geen werking van de echte installatie.
"""
import math
import random


class Installatie:
    def __init__(self, t0, huis, pv, soc=50.0, zaad=1, fase=(0.4, 0.35, 0.25), verval=None, uitval=(), negeer=0.0,
                 stil=(), p1_uitval=(), afval=(), capaciteit=20.0, extra_fase=None, traag=5, rust_w=40.0, afronding=round, blind=None, temp=22, verlies=0.0, hap=0.0):
        self.r = random.Random(zaad)
        self.hap, self.r_hap = hap, random.Random(zaad + 1000)      # kans dat een fasewaarde een telegram overslaat en blijft staan
        self.t, self.huis, self.pv = t0, huis, pv
        self.soc, self.cap = soc, capaciteit
        self.fase, self.extra_fase = fase, extra_fase
        self.traag = traag               # dode tijd van de batterij, s
        self.rust_w = rust_w             # W, verlies in rust
        self.afronding = afronding       # hoe de batterij afrondt op hele procenten is niet bekend
        self.blind = blind               # t -> stroom (A) per fase die geen vermogen levert, haaks op de rest
        self.temp = temp                 # omvormertemperatuur, vast of t -> °C
        self.verlies = verlies           # kans dat een geschreven vermogen verloren gaat
        self.sw = {"laden": (0, t0), "ontladen": (0, t0)}      # vermogen zoals Home Assistant het toont
        self.pijp = [0.0] * (traag + 1)
        self.aan = {"laden": False, "ontladen": False}
        self.w = {"laden": 0, "ontladen": 0}
        self.start = {"laden": None, "ontladen": None}
        self.duur = {"laden": 310, "ontladen": 310}
        self.verval_vast = verval
        self.negeer, self.negeer_tot = negeer, {"laden": 0, "ontladen": 0}
        self.rij = []                    # opdrachten onderweg: (tijd, soort, richting, waarde)
        self.accu = 0.0                  # werkelijk W DC, + is laden
        self.uitval, self.stil, self.p1_uitval, self.afval = list(uitval), list(stil), list(p1_uitval), list(afval)
        self.volgende_p1, self.volgende_omv = t0, t0
        self.m, self.s = {}, {"laden": (False, t0), "ontladen": (False, t0)}
        self.som = dict(afname=0.0, levering=0.0, geladen=0.0, ontladen=0.0, naar_net=0.0, gemist=0.0, ref_afname=0.0, ref_levering=0.0)
        self.log = []
        self.max_fase_a = 0.0
        self.boven_25a_s = self.reeks_25a = self.langst_25a_s = 0
        self.min_soc = self.max_soc = soc

    def _weg(self, lijst, t):
        return any(a <= t < b for a, b in lijst)

    def voer_uit(self, acties):
        for a in acties:
            if a[0] == "vermogen":
                self.sw[a[1]] = (int(a[2]), self.t)
                if self.verlies and self.r.random() < self.verlies:
                    continue
            # wachtrij van solis_modbus 4.7.0: een opdracht ouder dan 30 s vervalt
            self.rij.append((self.t + self.r.uniform(.5, 2.5), self.t, *a))

    def _registers(self):
        t = self.t
        if self._weg(self.uitval, t):
            self.rij = [x for x in self.rij if t - x[1] < 30]
            return
        nu, self.rij = [x for x in self.rij if x[0] <= t], [x for x in self.rij if x[0] > t]
        for _, _, soort, r, v in nu:
            if soort == "vermogen":
                self.w[r] = int(v) // 10 * 10
            else:
                if v and not self.aan[r]:
                    self.start[r] = t if t >= self.negeer_tot[r] else None
                    self.duur[r] = self.verval_vast or self.r.uniform(278, 323)
                if not v and self.aan[r] and self.r.random() < self.negeer:
                    self.negeer_tot[r] = t + self.r.uniform(120, 240)
                self.aan[r] = bool(v)
            # HA toont na het schrijven direct de nieuwe stand
            if soort == "schakel":
                self.s[r] = (bool(v), t)

    def _bms_a(self):
        return 10 if self.soc >= 89 else 20 if self.soc >= 88 else 50

    def stap(self):
        """Eén seconde verder. Geeft True als er een nieuwe netmeting is."""
        self.t += 1
        t = self.t
        self._registers()
        for a in [a for a in self.afval if a <= t]:
            self.afval.remove(a)
            for r in self.aan:
                self.aan[r] = False
                self.start[r] = None
        doel = 0.0
        for r, teken in (("laden", 1), ("ontladen", -1)):
            if self.aan[r] and self.start[r] is not None and t - self.start[r] < self.duur[r]:
                doel = teken * min(self.w[r], 10000)
        v = 380 + .6 * self.soc
        doel = min(doel, self._bms_a() * v) if doel > 0 else max(doel, -50 * v)
        if self._weg(self.stil, t) or (doel > 0 and self.soc >= 100) or (doel < 0 and self.soc <= 0):
            doel = 0.0
        # dode tijd en daarna snel volgen
        self.pijp = (self.pijp + [doel])[-self.traag - 1:]
        self.accu += .6 * (self.pijp[0] - self.accu)
        if abs(self.accu) < 5:
            self.accu = 0.0
        self.soc += (self.accu - self.rust_w) / 3.6e6 / self.cap * 100
        self.min_soc, self.max_soc = min(self.min_soc, self.soc), max(self.max_soc, self.soc)
        ac = self.accu / .985 if self.accu > 0 else self.accu * .981
        h, pv = self.huis(t), self.pv(t)
        ref = h - pv
        net = ref + ac
        s = self.som
        s["afname"] += max(0, net) / 3.6e6
        s["levering"] += max(0, -net) / 3.6e6
        s["ref_afname"] += max(0, ref) / 3.6e6
        s["ref_levering"] += max(0, -ref) / 3.6e6
        s["geladen"] += max(0, self.accu) / 3.6e6
        s["ontladen"] += max(0, -self.accu) / 3.6e6
        s["naar_net"] += min(max(0, -ac), max(0, -net)) / 3.6e6
        s["gemist"] += (min(max(0, -net), max(0, -ref)) if self.soc < 95 else 0) / 3.6e6
        x = self.extra_fase(t) if self.extra_fase else (0, 0, 0)
        som_x = sum(x)
        f = [(h - som_x) * self.fase[n] + x[n] - pv / 3 + ac / 3 for n in range(3)]
        q = self.blind(t) if self.blind else (0, 0, 0)
        amp = [math.hypot(f[n] / 232, q[n]) for n in range(3)]
        a_max = max(amp)
        self.max_fase_a = max(self.max_fase_a, a_max)
        self.boven_25a_s += a_max > 25
        self.reeks_25a = self.reeks_25a + 1 if a_max > 25 else 0
        self.langst_25a_s = max(self.langst_25a_s, self.reeks_25a)
        nieuw = False
        if t >= self.volgende_p1:
            self.volgende_p1 = t + (10 if self.r.random() < .97 else 20)
            if not self._weg(self.p1_uitval, t):
                nieuw = True
                self.m["p1"] = (round(net), t)
                for n in range(3):
                    for naam, w in (("fase", round(f[n])), ("stroom", int(amp[n])), ("spanning", 232)):
                        if not self.hap or f"{naam}{n + 1}" not in self.m or self.r_hap.random() >= self.hap:
                            self.m[f"{naam}{n + 1}"] = (w, t)
                self.m["pv"] = (round(pv), t)
        if t >= self.volgende_omv:
            self.volgende_omv = t + self.r.choice((10, 14, 16, 17, 17, 18, 22, 34))
            if not self._weg(self.uitval, t):
                self.m.update(accu=(round(self.accu), t), soc=(self.afronding(self.soc), t), bms_v=(round(v, 1), t),
                              bms_laad_a=(self._bms_a(), t), bms_ontlaad_a=(50, t), temp=(self.temp(t) if callable(self.temp) else self.temp, t))
                for r in self.aan:
                    self.s[r] = (self.aan[r], t)
                    self.sw[r] = (self.w[r], t)
        return nieuw
