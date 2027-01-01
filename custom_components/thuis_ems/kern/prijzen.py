"""Prijzenboek: afname en teruglevering per kwartier, met bron, versie en geheugen (doel 2, 3, 10, 13)."""
from .basis import KW, getal, lokaal, tijd

BTW = 1.21
MARGE = 0.02  # inkoopvergoeding Zonneplan


def _bedrag(r, naam, deler=1.0):
    v = r.get(naam)
    if isinstance(v, dict):
        v = v.get("amount")
    v = getal(v)
    return None if v is None else v / deler


class Prijzenboek:
    def __init__(self):
        self.rij = {}       # kwartier -> prijsvelden, euro/kWh inclusief btw
        self.versie = 0

    # ---- ontvangen ----
    def ontvang(self, nu, regels, bron="zonneplan"):
        """Neemt nieuwe of gewijzigde kwartieren over. Geeft de gewijzigde kwartieren terug.
        Een onbruikbare regel wist nooit een eerder geldige prijs (doel 10b)."""
        gewijzigd = []
        for r in regels or []:
            if not isinstance(r, dict):
                continue
            a, b = tijd(r.get("start_date")), tijd(r.get("end_date"))
            if a is None or b is None or a % KW or (b - a) % KW or not 0 < b - a <= 3600:
                continue
            x = dict(vol=_bedrag(r, "price_tax_included", 1e7), ex=_bedrag(r, "price_tax_excluded", 1e7),
                     zon=_bedrag(r, "return_price"), basis=_bedrag(r, "return_price_base"),
                     markt=_bedrag(r, "epex_price"))
            for k in ("zon", "basis", "markt"):
                x[k] = None if x[k] is None else x[k] * BTW
            if x["vol"] is None or not -10 <= x["vol"] <= 10:
                continue
            for k in range(int(a), int(b), KW):
                oud = self.rij.get(k)
                if oud and oud["bron"] == bron and all(oud[v] == x[v] for v in x):
                    continue
                self.versie += 1
                self.rij[k] = dict(x, bron=bron, t=nu, versie=self.versie)
                gewijzigd.append(k)
        return gewijzigd

    def schat(self, nu, markt):
        """Vult ontbrekende kwartieren met een schatting uit de marktprijs (Nordpool), herkenbaar als schatting.
        De toeslag wordt per kalenderjaar geleerd uit kwartieren waarvan beide prijzen bekend zijn."""
        toeslag = {}
        for k, m in markt.items():
            r = self.rij.get(k)
            if r and r["bron"] != "schatting" and getal(m) is not None:
                toeslag.setdefault(lokaal(k).year, []).append(r["vol"] - m)
        n = 0
        for k, m in markt.items():
            m = getal(m)
            if m is None or k % KW or (k in self.rij and self.rij[k]["bron"] != "schatting"):
                continue
            # toeslag van hetzelfde jaar; anders van het dichtstbijzijnde jaar. Het blijft een schatting.
            jaren = sorted((abs(j - lokaal(k).year), j) for j, x in toeslag.items() if len(x) >= 4)
            if not jaren:
                continue
            v = toeslag[jaren[0][1]]
            vol = m + sum(v) / len(v)
            oud = self.rij.get(k)
            if oud and abs(oud["vol"] - vol) < 1e-9:
                continue
            self.versie += 1
            self.rij[k] = dict(vol=vol, ex=None, zon=None, basis=m, markt=m, bron="schatting", t=nu, versie=self.versie)
            n += 1
        return n

    def snoei(self, voor):
        for k in [k for k in self.rij if k < voor]:
            del self.rij[k]

    # ---- gebruiken ----
    def volledig(self, k):
        """Volledige afnameprijs van precies dit kwartier, of None. Bewaard over herstart en internetuitval."""
        r = self.rij.get(k)
        return r["vol"] if r else None

    def tarief(self, k, overschot=False):
        """koop / zon / basis in euro per kWh. zon geldt tot de bonusgrens, basis daarboven.
        2026: saldering; vanaf 1 januari 2027 00:00 NL: afname en teruglevering apart (doel 3)."""
        r = self.rij.get(k)
        if not r:
            return None
        u = dict(k=k, vol=r["vol"], koop=r["vol"], zon=None, basis=None, betwist=False,
                 bron=r["bron"], versie=r["versie"])
        zon, basis = r["zon"], r["basis"]
        if lokaal(k).year < 2027:
            if overschot:
                # jaar met meer teruglevering dan afname: energiebelasting valt weg in de marge
                u.update(koop=r["ex"] if r["ex"] is not None else r["vol"], zon=zon, basis=basis)
            else:
                bonus = zon - basis if zon is not None and basis is not None else 0.0
                u.update(zon=r["vol"] + bonus, basis=r["vol"])
        else:
            u.update(zon=zon if zon is not None else basis, basis=basis)
            m = r["markt"]
            # Tussen -0,02 en 0 noemt Zonneplan twee regels (doel 3, punt 4): plan met de laagste, boek als betwist.
            if m is not None and -MARGE < m < 0:
                u["betwist"] = True
                if u["zon"] is not None:
                    u["zon"] = min(u["zon"], m)
        return u

    def boektarief(self, k, overschot=False):
        """Tarief voor de geldtellers. Het plan gebruikt tarief(); die uitkomst verandert hier niet.
        Vanaf 2027 wordt teruglevering zonder btw uitbetaald. Afname is gelijk aan die van tarief()."""
        t = self.tarief(k, overschot)
        if t is None or lokaal(k).year < 2027:
            return t
        for v in ("zon", "basis"):
            t[v] = None if t[v] is None else t[v] / BTW
        return t

    @staticmethod
    def vergoeding(tarief, kwh, stand, grens):
        """Opbrengst van teruglevering; een kwartier op de bonusgrens wordt gesplitst (doel 2).
        stand = teruglevering dit kalenderjaar vóór dit kwartier, of None als die onbekend is."""
        if kwh <= 0:
            return 0.0
        z, b = tarief["zon"], tarief["basis"]
        if z is None and b is None:
            return None
        if z == b or b is None:
            return kwh * z
        deel = kwh if stand is None else min(kwh, max(0.0, grens - stand))
        return deel * z + (kwh - deel) * b

    # ---- opslag ----
    def bewaar(self):
        return dict(versie=self.versie, rij={str(k): r for k, r in self.rij.items()})

    @classmethod
    def laad(cls, d):
        s = cls()
        s.versie = int(d.get("versie", 0))
        s.rij = {int(k): r for k, r in d.get("rij", {}).items()}
        return s
