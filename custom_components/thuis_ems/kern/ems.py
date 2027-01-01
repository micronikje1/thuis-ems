"""Samenhang: metingen -> balans -> plan -> besluit -> opdracht -> bewaking -> boekhouding.

Deze klasse kent Home Assistant niet. De koppeling en de simulatie gebruiken precies dezelfde code.
Alleen als `sturen` aan staat, geeft tik() acties terug; anders is het schaduwbedrijf (doel 22).
"""
from math import exp

from . import VERSIE
from .aandrijving import LADEN, ONTLADEN, Aandrijving
from .basis import KW, dag, dagbegin, getal, klem, kwartier, lokaal
from .bewaking import Bewaking
from .boekhouding import Boekhouding
from .instellingen import Instellingen
from .planner import Planner
from .prijzen import Prijzenboek
from .prognose import AIRCO_DAG, Verbruik, Zon
from .regelaar import P1, Regelaar
from .schaduw import Schaduw


def reken_plan(inst, invoer):
    """Zuivere berekening op een momentopname; mag in een andere draad lopen."""
    p = Planner(inst, invoer["bms"]).plan(invoer["t"], invoer["soc"], invoer["kw"], invoer["staart"])
    p["gaten"], p["prijzen_tot"], p["zon_meting"] = invoer["gaten"], invoer["prijzen_tot"], invoer["zon_meting"]
    return p


class EMS:
    def __init__(self, inst=None, nu=None):
        self.i = inst or Instellingen()
        self.prijzen = Prijzenboek()
        self.verbruik = Verbruik(self.i.leer_n, self.i.leer_min)
        self.zon = Zon(self.i)
        self.regelaar = Regelaar(self.i, self.prijzen)
        self.aandrijving = Aandrijving(self.i)
        self.bewaking = Bewaking()
        self.boek = Boekhouding(self.i, self.prijzen)              # de echte installatie, wie er ook stuurt
        self.boek_schaduw = Boekhouding(self.i, self.prijzen)      # de denkbeeldige batterij
        self.schaduw = None
        self.denkbeeldig = True      # in schaduwbedrijf met een denkbeeldige batterij rekenen
        self.sturen = False
        self.afbouw = False          # na intrekken van de vrijgave: stoppen tot de terugmelding klopt
        self.plan = None
        self.plan_fout = None
        self.plan_nodig = "start"
        self.besluit = None
        self.vorige_t = None
        self.uur_t = None
        self.dag_t = None
        self.huis = self.huis_t = None       # huisverbruik bij de laatste netmeting: net + opwek + batterij, W
        self.huis_nu = None          # voortschrijdend gemiddelde daarvan, W
        self.pv_nu, self.pv_t = None, 0.0    # idem van de gemeten opwek, W
        self.kw_plan = None          # netlading die bij het begin van het kwartier gepland was
        self.prijs_t = None

    # ================= gegevens =================
    def neem_prijzen(self, nu, regels):
        n = self.prijzen.ontvang(nu, regels)
        if regels:
            self.prijs_t = nu
        if n:
            self.plan_nodig = f"{len(n)} nieuwe of gewijzigde kwartierprijzen"
            self.bewaking._log(nu, "prijzen", self.plan_nodig + f", versie {self.prijzen.versie}")
        return n

    def neem_markt(self, nu, markt):
        if self.prijzen.schat(nu, markt):
            self.plan_nodig = "geschatte prijzen"

    def neem_zon(self, nu, regels, t_bron):
        if self.zon.ontvang(nu, regels, t_bron):
            self.plan_nodig = "nieuwe zonverwachting"

    # ================= plannen =================
    def plan_invoer(self, nu, soc, bms=None, buiten=None, airco_aan=True):
        """Momentopname voor de planner. Geeft None als er geen prijs voor het lopende kwartier is."""
        i, k0 = self.i, kwartier(nu)
        einde = dagbegin(nu, 2)
        bekend = [k for k in range(k0, einde, KW) if k in self.prijzen.rij]
        if not bekend:
            return None
        tot = bekend[-1] + KW
        niv, dt = self.verbruik.niveau(), self.verbruik.dagtype_beter()
        uren = {}

        negen = next(t for t in range(k0 // 3600 * 3600 + 3600, k0 + 100000, 3600) if lokaal(t).hour == AIRCO_DAG)

        def huis(t):
            u = t // 3600 * 3600
            if u not in uren:
                # staat de airco nu uit, dan telt zij pas weer mee vanaf het volgende begin van de dagregeling
                uren[u] = [self.verbruik.uur(u, q, buiten, airco_aan or u >= negen, niv, dt) for q in i.vraag_q]
            return uren[u]

        tarieven = {k: self.prijzen.tarief(k, i.saldering_overschot) for k in bekend}
        gem = sum(t["koop"] for t in tarieven.values()) / len(tarieven)
        jaar = lokaal(k0).year
        stand = self.boek.leverstand(jaar)
        kw, gaten = [], []
        zon = [self.zon.kwartier(k, nu) for k in range(k0, tot, KW)]
        verwacht = zon[0][1]
        if self.pv_nu is not None:
            zon = self.zon.met_meting(zon, self.pv_nu / 1000)      # de gemeten opwek telt aflopend mee (doel 7)
        meting = dict(gemeten_w=None if self.pv_nu is None else round(self.pv_nu), verwacht_w=round(verwacht * 1000), plan_w=round(zon[0][1] * 1000))
        for n, k in enumerate(range(k0, tot, KW)):
            h = (k + KW - nu) / 3600 if n == 0 else .25
            t = tarieven.get(k)
            if t is None:
                # onbekend tijdvak: overbruggen met de gemiddelde prijs en zonder netladen; blijft zichtbaar (doel 13)
                gaten.append(k)
                t = dict(koop=max(gem, .01), vol=max(gem, .01), zon=0.0, basis=0.0, bron="onbekend", versie=None)
            verkoop = t["zon"] if stand is None or lokaal(k).year != jaar or stand < i.bonus_kwh else t["basis"]
            v = huis(k)
            if n < 4 and self.huis_nu is not None:
                # actuele belasting telt aflopend mee in het lopende uur (doel 7)
                f = .5 ** n
                v = [max(0.0, x + f * (self.huis_nu / 1000 - v[1])) for x in v]
            z = zon[n]
            kw.append(dict(t=k, h=max(h, .005), koop=t["koop"], vol=t["vol"], verkoop=verkoop if verkoop is not None else 0.0,
                           scen=[(v[c] * h, z[c] * h) for c in range(3)], geen_net=t["bron"] == "onbekend",
                           schatting=t["bron"] == "schatting", versie=t["versie"]))
        staart = 0.0
        for k in range(tot, tot + i.p17_uren * 3600, 3600):
            staart += max(0.0, huis(k)[1] - sum(self.zon.kwartier(k + 1800 * a, nu)[1] for a in (0, 1)) / 2)
        return dict(t=nu, soc=soc, kw=kw, staart=staart, bms=dict(bms or {}, soc=soc), gaten=gaten, prijzen_tot=tot,
                    zon_meting=meting)

    def zet_plan(self, nu, plan, fout=None):
        self.plan_fout = fout
        if plan is None:
            return
        plan["versie"] = VERSIE
        self.plan = plan
        self.plan_nodig = None
        k = plan["kosten"]
        self.bewaking.noteer(nu, "plan", f"{plan['reden']}; reserve {plan['reserve']:.0f}%"
                             + (f", laden tot {plan['doel']:.0f}%" if plan["netladen"] else "")
                             + f"; verschil met niet netladen {k['zonder_netladen'] - k['met_netladen']:.2f} euro")

    def nieuw_plan(self, nu, soc, **k):
        """Direct plannen (simulatie en tests)."""
        inv = self.plan_invoer(nu, soc, **k)
        self.zet_plan(nu, reken_plan(self.i, inv) if inv else None, None if inv else "geen prijs bekend")
        return self.plan

    def wil_plan(self, nu):
        """Reden om nu te herplannen, of None. In de laatste minuut van een kwartier blijft het plan staan."""
        p = self.plan
        if p is None:
            return self.plan_nodig or "geen plan"
        if p["q0"] != kwartier(nu):
            return "nieuw kwartier"
        if self.plan_nodig:
            return self.plan_nodig
        if kwartier(nu) + KW - nu < 45:
            return None
        return "interval" if nu - p["t"] >= self.i.plan_elke_s else None

    # ================= regelen =================
    def tik(self, nu, m, schakel, blokkade=None, ingesteld=None):
        """Eén regelstap. m: {bron: (waarde, tijd)}; schakel: {laden/ontladen: (bool, tijd)}.
        Geeft (acties, berichten)."""
        dt = 0.0 if self.vorige_t is None else klem(nu - self.vorige_t, 0.0, 60.0)
        self.vorige_t = nu
        berichten = []
        self._registreer(nu, m)
        self.m_echt = m
        if not self.sturen and self.denkbeeldig:
            m = self._schaduwmeting(nu, m)
        self.m = m
        b = self.besluit = self.regelaar.beslis(nu, m, self.plan, self.aandrijving, blokkade)
        acties, a = [], self.aandrijving
        if self.schaduw:
            self.schaduw.opdracht(nu, b["richting"], b["w"])
        if self.afbouw:
            self._afbouw(nu, schakel)
        if self.afbouw or self.sturen and not (self.regelaar.stand == "vrijgegeven" and a.fase == "uit"):
            acu = self.m_echt.get("accu")
            acties = a.tik(nu, b["richting"] if self.sturen else None, b["w"] if self.sturen else 0,
                           acu if acu and acu[0] is not None else None, schakel, b["volhouden"], ingesteld)
        berichten += self._bewaak(nu, dt, m, b, a)
        return acties, berichten

    def _afbouw(self, nu, schakel):
        """Na het uitzetten van de vrijgave: stoppen tot de omvormer dat bevestigt en daarna niets meer doen.
        Zet een andere regeling daarna een richting aan, dan blijft dit EMS daar af."""
        s = [schakel.get(r) or (None, 0) for r in (LADEN, ONTLADEN)]
        if any(v for v, _ in s) and self.afbouw_uit:
            self.bewaking._log(nu, "overdracht", "andere regeling heeft een richting aangezet; dit EMS grijpt niet in")
            self.afbouw = False
        elif self.aandrijving.fase == "uit" or nu - self.afbouw_t > 330:      # een opdracht verviel in de metingen na hoogstens 323 s
            self.afbouw = False
        elif all(v is False and t > self.afbouw_t + 5 for v, t in s):
            self.afbouw_uit = True          # 'uit' teruggelezen uit de omvormer, niet alleen zelf geschreven

    def zet_sturen(self, nu, aan, concurrenten=()):
        """Vrijgave. Weigert zolang een andere regeling actief is (doel 17). Geeft (acties, tekst)."""
        if aan and concurrenten:
            return [], "geweigerd: andere regeling actief: " + ", ".join(concurrenten)
        if aan == self.sturen:
            return [], "ongewijzigd"
        acties = []
        if aan:
            self.aandrijving.begin()
        else:
            self.aandrijving.stop(nu, acties)
            self.aandrijving.hist.clear()
        self.sturen, self.schaduw, self.afbouw = aan, None, not aan
        self.afbouw_t, self.afbouw_uit = nu, False
        self.regelaar.rest_hist.clear()
        self.regelaar.fase_hist.clear()
        self.regelaar.fase_t = None
        self.regelaar.modus = "rust"
        self.plan_nodig = "overdracht"
        self.bewaking._log(nu, "overdracht", "dit EMS stuurt" if aan else "dit EMS stuurt niet, geen opdrachten")
        return acties, "dit EMS stuurt" if aan else "dit EMS stuurt niet"

    def noodstop(self, nu, oorzaak):
        self.regelaar.zet_noodstop(nu, oorzaak)
        acties = []
        if self.sturen:
            self.aandrijving.stop(nu, acties)
        self.bewaking._log(nu, "noodstop", oorzaak)
        return acties

    def reset(self, nu, blokkade=None):
        klaar = not self.sturen or self.aandrijving.fase == "uit"
        t = self.regelaar.reset_noodstop(klaar, blokkade)
        self.bewaking._log(nu, "noodstop", "reset " + t)
        return t

    def _schaduwmeting(self, nu, m):
        soc = m.get("soc")
        if self.schaduw is None:
            if not soc or soc[0] is None:
                return m
            self.schaduw = Schaduw(self.i, self._schaduw_kwh / self.i.capaciteit_kwh * 100 if self._schaduw_kwh is not None else soc[0])
            self._schaduw_kwh = None
        s = self.schaduw
        s.stap(nu)
        v = s.vertaal(m, self.regelaar.ac)
        if v is not m and nu - m["p1"][1] <= self.i.oud_p1_stop and nu - m["accu"][1] <= self.i.oud_omvormer:
            self.boek_schaduw.meet(nu, v["p1"][0], v["accu"][0], m["pv"][0] if m.get("pv") else None, self.i.omzet_laden, self.i.omzet_ontladen)
        return v

    _schaduw_kwh = None
    m = {}
    m_echt = {}

    def laadstand(self):
        """Laadstand waarmee gepland wordt: de echte, of in schaduwbedrijf de denkbeeldige."""
        s = self.m.get("soc")
        return s[0] if s else None

    def voorraad(self, nu, soc_echt):
        """Legt de voorraad en haar waarde vast voor de correctie in het maandrapport."""
        w = (self.plan or {}).get("kosten", {}).get("eindprijs")
        if w is None:
            return
        i = self.i
        if soc_echt is not None:
            self.boek.zet_voorraad(nu, max(0.0, soc_echt - i.bodem) / 100 * i.capaciteit_kwh, w)
        if self.schaduw:
            self.boek_schaduw.zet_voorraad(nu, max(0.0, self.schaduw.soc - i.bodem) / 100 * i.capaciteit_kwh, w)

    def vergelijking(self, nu):
        """Schaduwuitkomst tegenover de regeling die werkelijk stuurt, over dezelfde kwartieren."""
        a, b = self.boek, self.boek_schaduw
        zelfde = [k for k in b.kw if k in a.kw and b.kw[k]["gemeten_s"] >= 850 and a.kw[k]["gemeten_s"] >= 850]
        if len(zelfde) < 96:
            return dict(status="nog geen volledige dag", kwartieren=len(zelfde))
        van, tot = min(zelfde), max(zelfde) + KW
        x, y = a.periode(van, tot, set(zelfde)), b.periode(van, tot, set(zelfde))
        def voorraad(boek):
            v = [z for _, z in sorted(boek.voorraad.items())]
            return v[-1]["eind"][1] * v[-1]["eind"][2] - v[0]["begin"][1] * v[-1]["eind"][2] if v else 0.0
        kx, ky = x["rekening"] + x["slijtage"] - voorraad(a), y["rekening"] + y["slijtage"] - voorraad(b)
        dagen = len(zelfde) / 96
        return dict(status="berekening", kwartieren=len(zelfde), dagen=round(dagen, 1), werkelijk=round(kx, 3), schaduw=round(ky, 3),
                    zonder_batterij=round(x["zonder_batterij"], 3), verschil=round(kx - ky, 3), verschil_per_dag=round((kx - ky) / dagen, 3),
                    niet_gewaardeerd_kwh=round(x["ongewaardeerd_kwh"], 3))

    # ================= registreren =================
    def _registreer(self, nu, m):
        g = lambda n, oud: m[n][0] if m.get(n) and m[n][0] is not None and nu - m[n][1] <= oud else None
        i = self.i
        p1, acu, pv = g("p1", i.oud_p1_stop), g("accu", i.oud_omvormer), g("pv", i.oud_pv)
        self.boek.meet(nu, p1, acu, pv, i.omzet_laden, i.omzet_ontladen)
        if pv is None and self.zon.kwartier(kwartier(nu), nu)[2] <= 0:
            pv = 0.0        # zonder verwachte zon is een ontbrekende opwekmeting geen onbekend huisverbruik
        if p1 is None or acu is None or pv is None:
            self.huis = self.huis_t = self.huis_nu = None
        else:
            h = max(0.0, p1 - self.regelaar.ac(acu) + pv)
            self.huis_nu = h if self.huis_nu is None else self.huis_nu + .03 * (h - self.huis_nu)
            if self.huis_t != m["p1"][1]:      # één waarde per netmeting
                self.huis, self.huis_t = h, m["p1"][1]
        if pv is None:
            self.pv_nu = None
        else:
            a = 1.0 if self.pv_nu is None else 1 - exp(-klem(nu - self.pv_t, 0.0, 3600.0) / i.zon_glad_s)
            self.pv_nu, self.pv_t = (pv if self.pv_nu is None else self.pv_nu + a * (pv - self.pv_nu)), nu

    def uurwerk(self, nu, stand=None, buiten=None, airco_aan=None):
        """Eén keer per uur leren uit volledig gemeten uren en de verwachting vastleggen.
        stand: tellerstanden {"airco": kWh, <toestel>: kWh}. Geeft True als er een nieuw uur is verwerkt."""
        u = int(nu // 3600 * 3600)
        if self.uur_t is None:
            self.uur_t = dict(t=u, stand=None)      # het eerste, onvolledige uur telt niet mee
            self.verbruik.leg_vast(nu, buiten, airco_aan is not False)
            return False
        if u <= self.uur_t["t"]:
            return False
        vorig, begin = self.uur_t["t"], self.uur_t["stand"]
        kwn = [self.boek.kw.get(vorig + KW * n) for n in range(4)]
        if u - vorig == 3600 and all(kwn) and sum(r["gemeten_s"] for r in kwn) >= 3600 * self.i.dekking:
            deel = {}
            for naam, v in (stand or {}).items():
                a, z = getal((begin or {}).get(naam)), getal(v)
                deel[naam] = z - a if a is not None and z is not None and z >= a - 1e-6 else None
            airco = deel.pop("airco", None)
            if airco is not None or not self.verbruik.met_airco:
                self.verbruik.leer(vorig, sum(r["huis"] for r in kwn), airco, deel, buiten, airco_aan)
            self.zon.leer_uur(vorig, sum(r["opwek"] for r in kwn))
        self.uur_t = dict(t=u, stand=dict(stand or {}))
        self.verbruik.leg_vast(nu, buiten, airco_aan is not False)
        self.boek.sluit_maand(nu)          # vóór het snoeien; werkt ook als de maandwissel tijdens een herstart viel
        d = dag(nu)
        if self.dag_t and self.dag_t != d:
            r = self.boek.dagrapport(nu, -1)
            opwek = r["controle"].get("opwek", {}).get("meter")
            self.zon.leer_dag(r["dag"], opwek if opwek is not None else r["opwek"], r["dekking"])
            self.boek.snoei(nu)
            self.boek_schaduw.snoei(nu)
            self.prijzen.snoei(dagbegin(nu, -self.i.bewaar_dagen - 1))
            j = lokaal(nu).year
            if self.dag_t[:4] != str(j):
                for x in (self.boek, self.boek_schaduw):
                    x.levering_begin.setdefault(j, 0.0)
        self.dag_t = d
        return True

    # ================= bewaken =================
    def _bewaak(self, nu, dt, m, b, a):
        w, uit, i = self.bewaking, [], self.i
        fout = b.get("fout") or {}
        for bron in (P1, "omvormer", "fasemeting", "BMS-grens", "temperatuur", "opwekmeting"):
            uit += w.toestand(nu, "meting_" + bron, bron in fout, f"{bron}: {fout.get(bron, '')}",
                              gevolg="Laden en ontladen staan stil." if bron in (P1, "omvormer", "BMS-grens", "temperatuur")
                              else "Laden en ontladen staan stil: zonder fasemeting is geen opdracht aantoonbaar veilig." if bron == "fasemeting" else "",
                              kritiek=bron in (P1, "omvormer"), na_s=60)
        soc = m["soc"][0] if m.get("soc") and "omvormer" not in fout else None
        if soc is not None:
            uit += w.toestand(nu, "laadstand", soc < i.soc_min or soc > i.soc_max,
                              f"laadstand {soc:g}% buiten {i.soc_min:g}-{i.soc_max:g}%",
                              gevolg="Verder ontladen is geblokkeerd." if soc < 50 else "Verder laden is geblokkeerd.",
                              actie=f"Bijladen tot {i.herstel_tot:g}% is gevraagd." if soc < i.soc_min and i.herstel_laden and self.sturen else "",
                              kritiek=True)
        k = kwartier(nu)
        r = self.prijzen.rij.get(k)
        onbekend = r is None or r["bron"] == "schatting"
        uit += w.toestand(nu, "prijs", onbekend, "Prijs onbekend - huisondersteuning als terugval",
                          gevolg="Economisch voordeel is niet bewezen.", na_s=120)
        plan_oud = self.plan is None or nu - self.plan["t"] > i.plan_geldig_s
        uit += w.toestand(nu, "plan", plan_oud, "geen geldig plan" + (f" ({self.plan_fout})" if self.plan_fout else ""),
                          gevolg="Geen netladen; het huis wordt ondersteund tot de laatste geldige reserve.", na_s=120)
        uit += w.toestand(nu, "zonverwachting", not self.zon.bruikbaar(nu), "zonverwachting ontbreekt of is verouderd",
                          gevolg="Er wordt met de laagste opwek van de laatste dagen gerekend.", na_s=600)
        uit += w.toestand(nu, "ondergrens", soc == i.soc_min, f"laadstand op de ondergrens van {i.soc_min:g}%",
                          actie="Bijladen is gevraagd." if i.herstel_laden else "Bijladen staat uit; in rust zakt de batterij verder.", na_s=600)
        uit += w.toestand(nu, "fase", bool(b.get("overbelast")), f"overbelasting die de batterij niet kan verhelpen: {b.get('overbelast')}",
                          kritiek=True, na_s=30)
        uit += w.toestand(nu, "noodstop", bool(self.regelaar.noodstop), "noodstop actief: "
                          + (self.regelaar.noodstop or {}).get("oorzaak", ""), actie="Reset is nodig om te hervatten.", kritiek=True)
        uit += self._tekort(nu)

        if self.sturen:
            md = a.melding
            uit += w.toestand(nu, "stop", "stop_onbevestigd" in md, md.get("stop_onbevestigd", "stop niet bevestigd"),
                              gevolg="De tegengestelde richting blijft geblokkeerd.", kritiek=True)
            if "vreemde_opdracht" in md:
                uit += w.meld(nu, "vreemd", md["vreemde_opdracht"], actie="Beide richtingen zijn uitgezet.", kritiek=True)
            elif "vreemd" in w.actief and nu - w.actief["vreemd"]["gezien"] > 300:
                uit += w.klaar(nu, "vreemd")
            if "uitgeput" in md:
                uit += w.meld(nu, "uitvoering_pauze", md["uitgeput"], gevolg="Tot die tijd staat de batterij stil.")
            elif "uitvoering_pauze" in w.actief and nu >= a.pauze_tot:
                uit += w.klaar(nu, "uitvoering_pauze")
            if a.herschreven >= 3:
                uit += w.meld(nu, "vermogen", md.get("ander_vermogen", "omvormer neemt het vermogen niet over"),
                              gevolg="De batterij kan meer of minder leveren dan gevraagd.", actie="Het vermogen wordt opnieuw geschreven.")
            elif "vermogen" in w.actief and a.herschreven == 0:
                uit += w.klaar(nu, "vermogen")
            if a.pogingen >= 3:
                uit += w.meld(nu, "uitvoering", md.get("geen_vermogen", "opdracht zonder vermogen"),
                              gevolg="De batterij levert niet wat is gevraagd.",
                              actie="Netladen wordt herhaald zolang het plan geldig is." if b["volhouden"] else "")
            elif "uitvoering" in w.actief and ((a.bevestigd_t or 0) > w.actief["uitvoering"]["gezien"]
                                               or not b["richting"] and nu > a.pauze_tot + 600):
                uit += w.klaar(nu, "uitvoering")

        # afwijkingen in kWh
        if P1 in fout or "omvormer" in fout or not dt:
            return uit
        p1, acu = m["p1"][0], m["accu"][0]
        ontl = max(0.0, -acu) * i.omzet_ontladen
        opw = m["pv"][0] if m.get("pv") and m["pv"][0] is not None else 0.0
        naar_net = min(ontl, max(0.0, -p1)) if ontl > 60 and p1 < -20 else 0.0
        r8 = w.meet(nu, dt, "batterij_naar_net", naar_net)
        uit += w.toestand(nu, "teruglevering", naar_net > 0 and r8["langste_s"] > i.export_s or r8["kwh"] > i.export_kwh,
                          f"batterij leverde vandaag {r8['kwh']:.2f} kWh aan het net (langst {r8['langste_s']:.0f} s)")
        gemist = max(0.0, -p1) - naar_net if p1 < -100 and opw > 100 and soc < i.soc_max and acu < .95 * (b.get("max_laden_w") or 0) else 0.0
        r5 = w.meet(nu, dt, "gemist_overschot", gemist)
        if self.sturen:
            uit += w.toestand(nu, "overschot", gemist > 0 and nu - w.loopt.get("gemist_overschot", nu) > 120,
                              f"overschot van {gemist:.0f} W wordt niet geladen ({b['reden']})")
        blok = b.get("prijsblokkade")
        r10 = w.meet(nu, dt, "ontladen_bij_negatieve_prijs", ontl if blok and ontl > 100 and r and r["vol"] < 0 else 0.0)
        uit += w.toestand(nu, "negatief", r10["duur_s"] > 30 and ontl > 100 and bool(blok), "batterij ontlaadt bij negatieve prijs", kritiek=True)
        if p1 > 100 and acu <= 60 and not b["richting"]:
            oorzaak = "prijsblokkering" if blok else "voorraad op" if soc <= i.bodem else "reserve voor later" \
                if b["niveau"] == 4 else "blokkering"
            w.meet(nu, dt, "huis_uit_net_" + oorzaak.replace(" ", "_"), p1)
        # netladen: gepland tegenover uitgevoerd, per kwartier
        if self.kw_plan is None or self.kw_plan["k"] != k:
            v = self.kw_plan
            if v and v["kwh"] > .3 and self.sturen:
                q = self.boek.kw.get(v["k"])
                gedaan = q["geladen"] if q else 0.0
                uit += w.toestand(nu, "netladen", gedaan < .6 * v["kwh"],
                                  f"netladen bleef achter: {gedaan:.2f} van {v['kwh']:.2f} kWh in het vorige kwartier",
                                  gevolg="De planner verdeelt het tekort over de volgende kwartieren.")
            p = self.plan
            if p and p["q0"] == k:
                self.kw_plan = dict(k=k, kwh=p["net_kwh"])
        # stand en reden in het logboek
        w.noteer(nu, "besluit", f"niveau {b['niveau']}: {b['reden'].split(' (')[0]}")
        return uit

    def _tekort(self, nu):
        """Verwacht tekort en economische keuze uit het plan, als aparte meldingen (doel 9)."""
        w, uit = self.bewaking, []
        t = (self.plan or {}).get("tekort") or {}
        kwh, oorzaak = t.get("tekort_kwh", 0), t.get("oorzaak")
        per = f"{lokaal(t['van']):%d-%m %H:%M} tot {lokaal(t['eind']):%d-%m %H:%M}" if t.get("van") else ""
        tekst = f"in het voorzichtige scenario {kwh:.1f} kWh uit het net, {per}; nodig {t.get('behoefte_kwh', 0):.1f} kWh, " \
                f"beschikbaar {t.get('beschikbaar_kwh', 0):.1f} kWh"
        eco = oorzaak == "laden loont niet"
        uit += w.toestand(nu, "economische_keuze", kwh > .5 and eco, "Economische keuze, bijladen loont niet: " + tekst, na_s=300)
        uit += w.toestand(nu, "tekort", kwh > .5 and not eco, f"Verwacht tekort door {oorzaak}: " + tekst, na_s=300)
        uit += w.toestand(nu, "prijsblokkering", t.get("prijsblokkering_kwh", 0) > .1,
                          f"negatieve prijs blokkeert {t.get('prijsblokkering_kwh', 0):.1f} kWh huisondersteuning", na_s=300)
        return uit

    # ================= opslag =================
    def bewaar_klein(self, nu):
        """Wat direct bewaard moet blijven: stand, noodstop, vrijgave en de prijzen vanaf gisteren."""
        p = self.prijzen.bewaar()
        p["rij"] = {k: r for k, r in p["rij"].items() if int(k) >= nu - 86400}
        return dict(versie=VERSIE, prijzen=p, regelaar=self.regelaar.bewaar(), zon=self.zon.bewaar(), bewaking=self.bewaking.bewaar())

    def laad_klein(self, d):
        p = Prijzenboek.laad(d.get("prijzen", {}))
        self.prijzen.rij.update(p.rij)
        self.prijzen.versie = max(self.prijzen.versie, p.versie)
        self.regelaar.laad(d.get("regelaar", {}))
        self.zon.laad(d.get("zon", {}))
        self.bewaking.laad(d.get("bewaking", {}))

    def bewaar(self):
        return dict(versie=VERSIE, prijzen=self.prijzen.bewaar(), verbruik=self.verbruik.bewaar(), zon=self.zon.bewaar(),
                    regelaar=self.regelaar.bewaar(), bewaking=self.bewaking.bewaar(), boek=self.boek.bewaar(), sturen=self.sturen,
                    boek_schaduw=self.boek_schaduw.bewaar(), schaduw=self.schaduw.bewaar() if self.schaduw else None)

    def laad(self, d):
        """Zet geheugen terug. Een oude opdracht wordt nooit hervat: de aandrijving begint met bevestigd stoppen."""
        self.prijzen = Prijzenboek.laad(d.get("prijzen", {}))
        self.regelaar.prijzen = self.boek.prijzen = self.boek_schaduw.prijzen = self.prijzen
        self.verbruik.laad(d.get("verbruik", {}))
        self.zon.laad(d.get("zon", {}))
        self.regelaar.laad(d.get("regelaar", {}))
        self.bewaking.laad(d.get("bewaking", {}))
        self.boek.laad(d.get("boek", {}))
        self.boek_schaduw.laad(d.get("boek_schaduw", {}))
        self._schaduw_kwh = (d.get("schaduw") or {}).get("kwh")
        self.aandrijving.begin()
        return self
