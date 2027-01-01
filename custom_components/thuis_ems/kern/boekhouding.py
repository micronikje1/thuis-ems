"""Energie per kwartier en de drie bedragen van doel 21: energierekening, besparing tegenover dezelfde woning
zonder batterij, en modelkosten met slijtage en voorraadwaarde.

Er worden kWh bewaard, geen euro's. De bedragen volgen steeds opnieuw uit het prijzenboek, zodat een late of
gecorrigeerde prijs tot 35 dagen terug vanzelf wordt verwerkt (herboeken).
"""
from datetime import datetime

from .basis import KW, NL, dag, dagbegin, getal, kwartier, lokaal

VELD = ("afname", "levering", "ref_afname", "ref_levering", "geladen", "ontladen", "opwek", "huis", "gemeten_s")


class Boekhouding:
    def __init__(self, inst, prijzen):
        self.i, self.prijzen = inst, prijzen
        self.kw = {}           # kwartier -> velden (kWh; gemeten_s in s)
        self.vorige = None     # (t, waarden) van de laatste geldige meting
        self.teller = {}       # dag -> tellerstanden begin en eind van de dag
        self.oud = {}          # maand -> afgesloten sommen ouder dan de bewaartermijn
        self.levering_begin = {}   # jaar -> teruglevering vóór de start van deze boekhouding, of None
        self.geleverd = {}     # jaar -> geboekte teruglevering
        self.voorraad = {}     # maand -> {"begin": [t, kWh, euro/kWh], "eind": [...]}
        self.afgewezen = {}    # dag -> oorzaak -> aantal
        self.maanden = {}      # maand -> vastgelegd oordeel over de minimumeis
        self.uur = None

    # ---- registreren ----
    def meet(self, nu, p1, accu_dc, pv, omzet_l, omzet_o):
        """Telt het gemiddelde van twee opeenvolgende metingen op; een gat langer dan 60 s wordt niet opgevuld."""
        if any(x is None for x in (p1, accu_dc)):
            self.afkeur(nu, "meting ontbreekt")
            self.vorige = None
            return
        ac = accu_dc / omzet_l if accu_dc > 0 else accu_dc * omzet_o
        ref = p1 - ac
        x = dict(afname=max(0, p1), levering=max(0, -p1), ref_afname=max(0, ref), ref_levering=max(0, -ref),
                 geladen=max(0, accu_dc), ontladen=max(0, -accu_dc), opwek=max(0, pv or 0), huis=max(0, ref + (pv or 0)))
        if self.vorige and 0 < nu - self.vorige[0] <= 60:
            t0, oud = self.vorige
            k0, k1 = kwartier(t0), kwartier(nu)
            stukken = [(k0, nu - t0)] if k0 == k1 else [(k0, k1 - t0), (k1, nu - k1)]
            for k, dt in stukken:
                r = self.kw.setdefault(k, dict.fromkeys(VELD, 0.0))
                r["gemeten_s"] += dt
                for v in x:
                    r[v] += oud[v] * dt / 3.6e6       # laatste waarde geldt tot de volgende meting
                j = lokaal(k).year
                self.geleverd[j] = self.geleverd.get(j, 0.0) + oud["levering"] * dt / 3.6e6
        elif self.vorige and nu - self.vorige[0] > 60:
            self.afkeur(nu, "meetgat langer dan 60 s")
        self.vorige = (nu, x)

    def afkeur(self, nu, oorzaak):
        d = self.afgewezen.setdefault(dag(nu), {})
        d[oorzaak] = d.get(oorzaak, 0) + 1
        for k in sorted(self.afgewezen)[:-40]:
            del self.afgewezen[k]

    def tellers(self, nu, **stand):
        """Meterstanden (kWh). Een teller die terugloopt begint een nieuwe reeks en wordt zichtbaar."""
        r = self.teller.setdefault(dag(nu), {})
        for naam, v in stand.items():
            v = getal(v)
            if v is None:
                continue
            x = r.setdefault(naam, dict(begin=v, eind=v, som=0.0, resets=0))
            if v < x["eind"] - 1e-6:
                x["resets"] += 1
            else:
                x["som"] += v - x["eind"]
            x["eind"] = v
        for k in sorted(self.teller)[:-40]:
            del self.teller[k]

    def zet_voorraad(self, nu, kwh, waarde):
        r = self.voorraad.setdefault(lokaal(nu).strftime("%Y-%m"), {})
        r.setdefault("begin", [round(nu), round(kwh, 3), round(waarde, 5)])
        r["eind"] = [round(nu), round(kwh, 3), round(waarde, 5)]

    # ---- waarderen ----
    def _bedragen(self, k, r, stand):
        t = self.prijzen.boektarief(k, self.i.saldering_overschot)
        if t is None or t["bron"] == "schatting" or t["zon"] is None and (r["levering"] > .001 or r["ref_levering"] > .001):
            return None
        g = self.i.bonus_kwh
        a = r["afname"] * t["koop"] - (self.prijzen.vergoeding(t, r["levering"], stand, g) or 0)
        z = r["ref_afname"] * t["koop"] - (self.prijzen.vergoeding(t, r["ref_levering"], stand, g) or 0)
        return a, z, r["geladen"] * self.i.slijtage, t["betwist"] and (r["levering"] > .001 or r["ref_levering"] > .001)

    def periode(self, van, tot, alleen=None):
        s = dict.fromkeys(VELD, 0.0)
        s.update(rekening=0.0, zonder_batterij=0.0, slijtage=0.0, kwartieren=0, gewaardeerd=0, ongewaardeerd_kwh=0.0, betwist=0)
        stand = {}
        for k in sorted(self.kw):
            r = self.kw[k]
            j = lokaal(k).year
            if j not in stand:
                stand[j] = self.levering_begin.get(j)
            nu_stand = stand[j]
            if stand[j] is not None:
                stand[j] += r["levering"]
            if not van <= k < tot or alleen is not None and k not in alleen:
                continue
            for v in VELD:
                s[v] += r[v]
            s["kwartieren"] += 1
            e = self._bedragen(k, r, nu_stand)
            if e is None:
                s["ongewaardeerd_kwh"] += r["afname"] + r["levering"]
                continue
            s["gewaardeerd"] += 1
            s["rekening"] += e[0]
            s["zonder_batterij"] += e[1]
            s["slijtage"] += e[2]
            s["betwist"] += bool(e[3])
        # dekking over het hele gevraagde tijdvak: ook ontbrekende uren aan het begin en het eind tellen mee
        s["dekking"] = min(1.0, s["gemeten_s"] / max(1, tot - van))
        s["besparing"] = s["zonder_batterij"] - s["rekening"]
        s["verlies"] = s["geladen"] - s["ontladen"]
        return s

    def dagrapport(self, nu, plus=0):
        van, tot = dagbegin(nu, plus), dagbegin(nu, plus + 1)
        s = self.periode(van, min(tot, nu))
        d = dag(van)
        # registratiecontroles (doel 18 en 21)
        t = self.teller.get(d, {})
        contr = {}
        for veld in ("afname", "levering", "opwek"):
            if veld in t:
                p1, ems = t[veld]["som"], s[veld]
                grens = max(self.i.registratie_kwh, self.i.registratie_deel * p1)
                contr[veld] = dict(meter=round(p1, 3), ems=round(ems, 3), verschil=round(ems - p1, 3),
                                   akkoord=abs(ems - p1) <= grens, resets=t[veld]["resets"])
        s["controle"] = contr
        s["afgewezen"] = self.afgewezen.get(d, {})
        s["volledig"] = s["dekking"] >= self.i.dekking and s["ongewaardeerd_kwh"] < .001 and all(c["akkoord"] for c in contr.values())
        s["dag"] = d
        return s

    def maandrapport(self, nu, terug=0):
        """Minimumeis: kosten met batterij (incl. slijtage, gecorrigeerd voor de voorraad) lager dan zonder batterij.
        Een lopende maand krijgt geen oordeel. Een afgesloten maand alleen als alles is gemeten en gewaardeerd (doel 21)."""
        van, tot = self._maand(nu, terug)
        s = self.periode(van, min(tot, nu))
        m = lokaal(van).strftime("%Y-%m")
        v = self.voorraad.get(m) or {}
        begin, eind = v.get("begin"), v.get("eind")
        s["voorraad"] = round(eind[1] * eind[2] - begin[1] * begin[2], 4) if begin and eind else 0.0
        s["voorraad_kwh"] = [begin[1], eind[1]] if begin and eind else None
        s["modelkosten"] = s["rekening"] + s["slijtage"] - s["voorraad"]
        s["voordeel"] = s["zonder_batterij"] - s["modelkosten"]
        s["maand"], s["afgesloten"] = m, nu >= tot
        mist = []
        if s["dekking"] < self.i.dekking:
            mist.append(f"{100 * s['dekking']:.1f}% van de maand gemeten, nodig {100 * self.i.dekking:.0f}%")
        if s["ongewaardeerd_kwh"] >= .001:
            mist.append(f"{s['ongewaardeerd_kwh']:.2f} kWh zonder prijs")
        if not begin or begin[0] > van + KW:
            mist.append("voorraad aan het begin van de maand ontbreekt")
        if s["afgesloten"] and (not eind or eind[0] < tot - KW):
            mist.append("voorraad aan het eind van de maand ontbreekt")
        for veld in ("afname", "levering"):
            meter = sum(r[veld]["som"] for d, r in self.teller.items() if d[:7] == m and veld in r)
            if meter and abs(s[veld] - meter) > max(self.i.registratie_kwh, self.i.registratie_deel * meter):
                mist.append(f"{veld}: boekhouding {s[veld]:.1f} kWh, meter {meter:.1f} kWh")
        s["ontbreekt"] = mist
        s["eis"] = "maand loopt nog" if not s["afgesloten"] else "onvolledig" if mist else "gehaald" if s["voordeel"] > 0 else "niet gehaald"
        return s

    @staticmethod
    def _maand(nu, terug=0):
        """Begin en einde (exclusief) van de kalendermaand van nu, of een aantal maanden terug."""
        d = lokaal(nu)
        n = d.year * 12 + d.month - 1 - terug
        grens = [int(datetime(x // 12, x % 12 + 1, 1, tzinfo=NL).timestamp()) for x in (n, n + 1)]
        return grens

    def sluit_maand(self, nu):
        """Legt het oordeel over de vorige maand vast; elke dag opnieuw zolang alle kwartieren er nog zijn (herboeken)."""
        van, _ = self._maand(nu, 1)
        if van < dagbegin(nu, -self.i.bewaar_dagen):
            return
        r = self.maandrapport(nu, 1)
        self.maanden[r["maand"]] = {k: round(r[k], 3) if isinstance(r[k], float) else r[k]
                                    for k in ("eis", "ontbreekt", "voordeel", "rekening", "zonder_batterij", "slijtage", "voorraad", "dekking")}

    def leverstand(self, jaar):
        b = self.levering_begin.get(jaar)
        return None if b is None else b + self.geleverd.get(jaar, 0.0)

    def snoei(self, nu):
        """Oude kwartieren gaan als maandsom verder."""
        grens = dagbegin(nu, -self.i.bewaar_dagen)
        weg = [k for k in self.kw if k < grens]
        if not weg:
            return
        dagen = sorted({dagbegin(k) for k in weg})
        for d0 in dagen:
            s = self.periode(d0, dagbegin(d0 + 43200, 1))
            r = self.oud.setdefault(lokaal(d0).strftime("%Y-%m"), {})
            for v in (*VELD, "rekening", "zonder_batterij", "slijtage", "ongewaardeerd_kwh"):
                r[v] = round(r.get(v, 0.0) + s[v], 5)
        for k in weg:
            j = lokaal(k).year
            if self.levering_begin.get(j) is not None:
                self.levering_begin[j] += self.kw[k]["levering"]
                self.geleverd[j] -= self.kw[k]["levering"]
            del self.kw[k]

    def totaal_besparing(self):
        """Besparing sinds de start, voor de terugverdientijd; stuurt niets (doel 21)."""
        s = self.periode(0, 1 << 40)
        return sum(r["zonder_batterij"] - r["rekening"] for r in self.oud.values()) + s["besparing"]

    def bewaar(self):
        return dict(kw={str(k): {a: round(b, 6) for a, b in r.items()} for k, r in self.kw.items()}, teller=self.teller,
                    oud=self.oud, levering_begin={str(k): v for k, v in self.levering_begin.items()},
                    geleverd={str(k): v for k, v in self.geleverd.items()}, voorraad=self.voorraad, afgewezen=self.afgewezen, maanden=self.maanden)

    def laad(self, d):
        self.kw = {int(k): r for k, r in d.get("kw", {}).items()}
        self.teller, self.oud, self.voorraad = d.get("teller", {}), d.get("oud", {}), d.get("voorraad", {})
        self.levering_begin = {int(k): v for k, v in d.get("levering_begin", {}).items()}
        self.geleverd = {int(k): v for k, v in d.get("geleverd", {}).items()}
        self.afgewezen, self.maanden = d.get("afgewezen", {}), d.get("maanden", {})
        return self
