"""Verwacht huisverbruik en verwachte opwek, met onzekerheid en foutmaat (doel 7, 14, 19).

Huisverbruik = basisprofiel per uur + apart gemeten apparaten (airco naar buitentemperatuur, overige naar startkans).
Het apparaatverbruik wordt van het basisprofiel afgetrokken, dus elk kWh telt één keer mee.
Alle keuzes gebruiken alleen gegevens die op dat moment al bekend waren.
"""
from .basis import KW, dag, dagbegin, getal, klem, kwantiel, lokaal, tijd

# Startwaarden in kWh per uur (00-01 uur eerst). Dit zijn aannames, geen metingen van een woning. Zij tellen alleen
# zolang er nog geen eigen leerdata is: na ongeveer vijf dagen rekent het EMS met het eigen verbruik.
START_BASIS = (.30, .30, .30, .30, .30, .35, .50, .60, .60, .55, .50, .50,
               .60, .55, .50, .50, .60, .90, 1.00, .90, .80, .70, .60, .40)
START_AIRCO = {"start": (1.5, 1.3, 1.1, .9), "dag": (1.2, 1.0, .8, .6), "nacht": (.8, .6, .2, .0)}
GEWICHT_START = 2
AIRCO_DAG, AIRCO_NACHT = 9, 23


def dagdeel(uur):
    return "start" if uur == AIRCO_DAG else "dag" if AIRCO_DAG < uur < AIRCO_NACHT else "nacht"


def temperatuurklasse(t):
    return 1 if t is None else 0 if t <= 0 else 1 if t <= 4 else 2 if t <= 8 else 3


class Verbruik:
    """Leert per volledig gemeten uur. Kwantielen uit de laatste 14 gelijke uren, met een halve niveaucorrectie
    over de laatste drie dagen. """

    def __init__(self, n=14, minimaal=5):
        self.n, self.min = n, minimaal
        self.basis = {}       # uur -> [[t, kWh]] zonder apart gemeten apparaten
        self.airco = {}       # dagdeel -> klasse -> [kWh]
        self.toestel = {}     # naam -> uur -> [kWh]
        self.recent = []      # [t, werkelijk, verwacht P50, verwacht P80, referentie, met dagtype]
        self.vooraf = {}      # t uur -> [P50, P80, referentie, dagtype], vooraf vastgelegd
        self.afgekeurd = 0
        self.met_airco = True

    # ---- leren ----
    def leer(self, t, huis, airco=None, toestellen=None, buiten=None, airco_aan=None):
        """t = begin van een volledig gemeten uur; huis in kWh. Nul en onmogelijke waarden tellen niet mee."""
        huis = getal(huis)
        toestellen = {k: getal(v) for k, v in (toestellen or {}).items()}
        apart = [v for v in [getal(airco), *toestellen.values()] if v is not None]
        if huis is None or not 0.02 < huis <= 17.3 or any(not 0 <= v <= 17.3 for v in apart) or sum(apart) > huis + .1:
            self.afgekeurd += 1
            return False
        t, uur = int(t), str(lokaal(t).hour)
        basis = max(0.0, huis - sum(apart))
        rij = [r for r in self.basis.get(uur, []) if r[0] != t] + [[t, round(basis, 4)]]
        self.basis[uur] = sorted(rij)[-28:]
        if getal(airco) is not None and airco_aan:
            b = self.airco.setdefault(dagdeel(int(uur)), {}).setdefault(str(temperatuurklasse(getal(buiten))), [])
            b.append(round(getal(airco), 4))
            del b[:-14]
        for naam, v in toestellen.items():
            if v is not None:
                b = self.toestel.setdefault(naam, {}).setdefault(uur, [])
                b.append(round(v, 4))
                del b[:-28]
        v = self.vooraf.pop(t, None)
        if v:
            self.recent = (self.recent + [[t, round(huis, 4), *v]])[-24 * 28:]
        self.vooraf = {k: x for k, x in self.vooraf.items() if k > t}
        return True

    def _rij(self, uur, weekend=None):
        r = self.basis.get(str(uur), [])
        if weekend is not None:
            z = [v for t, v in r if (lokaal(t).weekday() >= 5) == weekend]
            if len(z) >= self.min:
                return z
        return [v for _, v in r[-self.n:]]

    def _basis(self, uur, q, weekend=None):
        r = self._rij(uur, weekend)
        if len(r) >= self.min:
            return kwantiel(r, q)
        return START_BASIS[uur] * (1 if q >= .8 else .8 if q >= .5 else .65)

    def niveau(self):
        """Halve correctie als de laatste drie dagen hoger of lager lagen dan het profiel."""
        r = sorted((t, v, int(u)) for u, x in self.basis.items() for t, v in x)[-72:]
        if len(r) < 48:
            return 1.0
        som = sum(self._basis(u, .5) for _, _, u in r)
        return klem(sum(v for _, v, _ in r) / som, .67, 1.5) ** .5 if som > 0 else 1.0

    def dagtype_beter(self):
        r = [x for x in self.recent if x[5] is not None][-24 * 14:]
        if len(r) < 24 * 7:
            return False
        return sum(abs(x[1] - x[5]) for x in r) < .98 * sum(abs(x[1] - x[2]) for x in r)

    def _airco(self, uur, klasse):
        d = dagdeel(uur)
        r = self.airco.get(d, {}).get(str(klasse), [])
        return (sum(r) + GEWICHT_START * START_AIRCO[d][klasse]) / (len(r) + GEWICHT_START)

    def _toestel(self, uur, q):
        """Startkans maal gemiddeld verbruik als het toestel loopt; in het hoge scenario het volle verbruik bij kans >= 20%."""
        som = 0.0
        for u in self.toestel.values():
            r = u.get(str(uur), [])
            aan = [v for v in r if v > .05]
            if len(r) >= self.min and aan:
                kans, gem = len(aan) / len(r), sum(aan) / len(aan)
                som += gem if q >= .8 and kans >= .2 else kans * gem
        return som

    # ---- voorspellen ----
    def uur(self, t, q, buiten=None, airco_aan=True, niveau=None, dagtype=None):
        """Verwachte kWh in het uur dat t bevat, voor kwantiel q."""
        d = lokaal(t)
        dagtype = self.dagtype_beter() if dagtype is None else dagtype
        b = self._basis(d.hour, q, d.weekday() >= 5 if dagtype else None) * (self.niveau() if niveau is None else niveau)
        if self.met_airco and airco_aan:
            b += self._airco(d.hour, temperatuurklasse(buiten))
        return b + self._toestel(d.hour, q)

    def referentie(self, t):
        """Eenvoudige referentie: gemiddelde van dezelfde uren in de laatste zeven dagen, zonder correctie."""
        r = [v for _, v in self.basis.get(str(lokaal(t).hour), [])[-7:]]
        return sum(r) / len(r) if r else START_BASIS[lokaal(t).hour] * .8

    def leg_vast(self, nu, buiten=None, airco_aan=True):
        """Bewaart één keer per uur de verwachting voor de uren hierna, zodat zij later eerlijk te toetsen is."""
        niv, dt = self.niveau(), self.dagtype_beter()
        for k in range(1, 37):
            t = int(nu // 3600 * 3600 + k * 3600)
            if t in self.vooraf:
                continue
            los = self.uur(t, .5, buiten, airco_aan, niv, dt) - self._basis(lokaal(t).hour, .5, lokaal(t).weekday() >= 5 if dt else None) * niv
            self.vooraf[t] = [round(self.uur(t, .5, buiten, airco_aan, niv, False), 4),
                              round(self.uur(t, .8, buiten, airco_aan, niv, dt), 4),
                              round(self.referentie(t) + los, 4),
                              round(self.uur(t, .5, buiten, airco_aan, niv, True), 4)]

    def foutmaat(self, dagen=14):
        r = self.recent[-24 * dagen:]
        if len(r) < 24:
            return dict(uren=len(r), status="nog te weinig uren")
        n = len(r)
        return dict(uren=n, status="ok", mae=round(sum(abs(x[1] - x[2]) for x in r) / n, 3),
                    afwijking=round(sum(x[2] - x[1] for x in r) / n, 3),
                    mae_referentie=round(sum(abs(x[1] - x[4]) for x in r) / n, 3),
                    boven_p80=round(sum(x[1] > x[3] for x in r) / n, 3), dagtype=self.dagtype_beter())

    def geleerd(self):
        return sum(1 for u in range(24) if len(self._rij(u)) >= self.min)

    def bewaar(self):
        return dict(basis=self.basis, airco=self.airco, toestel=self.toestel, recent=self.recent,
                    vooraf={str(k): v for k, v in self.vooraf.items()}, afgekeurd=self.afgekeurd)

    def laad(self, d):
        self.basis, self.airco = d.get("basis", {}), d.get("airco", {})
        self.toestel, self.recent = d.get("toestel", {}), d.get("recent", [])
        self.vooraf = {int(k): v for k, v in d.get("vooraf", {}).items()}
        self.afgekeurd = d.get("afgekeurd", 0)
        return self


class Zon:
    """Solcast P10/P50/P90 met een begrensde correctie, geleerd van vooraf vastgelegde voorspellingen."""

    def __init__(self, inst):
        self.i = inst
        self.reeks = {}      # begin halfuur -> [p10, p50, p90] kW
        self.ontvangen = None
        self.vooraf = {}     # dag -> {"vandaag"/"morgen": [t_uitgifte, kWh]}
        self.paren = []      # [dag, voorspeld, gemeten, met correctie, voorspeld morgen]
        self.factor = 1.0
        self.uur = {}        # uur -> [kWh] laatste zeven dagen, voor de terugval
        self.laatste_dag = None

    def ontvang(self, nu, regels, t_bron):
        nieuw = {}
        for r in regels or []:
            t = tijd(r.get("period_start")) if isinstance(r, dict) else None
            p = [getal(r.get(k)) for k in ("pv_estimate10", "pv_estimate", "pv_estimate90")] if t else [None]
            if t is None or t % 1800 or p[1] is None or not 0 <= p[1] <= 15:
                continue
            p = [p[1] if x is None else klem(x, 0, 15) for x in p]
            nieuw[int(t)] = [min(p[0], p[1]), p[1], max(p[1], p[2])]
        if not nieuw:
            return False
        anders = any(self.reeks.get(k) != v for k, v in nieuw.items())
        self.reeks = {k: v for k, v in {**self.reeks, **nieuw}.items() if k >= dagbegin(nu, -1)}
        self.ontvangen = max(self.ontvangen or 0, t_bron)
        self._leg_vast(nu)
        return anders

    def _dagsom(self, d0):
        v = [x[1] for k, x in self.reeks.items() if d0 <= k < dagbegin(d0 + 43200, 1)]
        return sum(v) / 2 if len(v) >= 46 else None

    def _leg_vast(self, nu):
        uur = lokaal(nu).hour
        for naam, d0, mag in (("vandaag", dagbegin(nu), uur < 7), ("morgen", dagbegin(nu, 1), uur >= 18)):
            som = self._dagsom(d0) if mag else None
            if som is not None:
                self.vooraf.setdefault(dag(d0), {})[naam] = [int(nu), round(som, 3)]
        for k in sorted(self.vooraf)[:-40]:
            del self.vooraf[k]

    def bruikbaar(self, nu):
        return self.ontvangen is not None and nu - self.ontvangen <= self.i.zon_oud_s

    def leer_dag(self, d, gemeten, dekking):
        """d = 'jjjj-mm-dd' van een afgelopen dag. Meetuitval en een stilstaande installatie tellen niet mee."""
        v = self.vooraf.get(d, {})
        a = (v.get("vandaag") or v.get("morgen") or [None, None])[1]
        g = getal(gemeten)
        if a is None or g is None or dekking < self.i.dekking or a < .5 or g < .05 * a or any(p[0] == d for p in self.paren):
            return False
        self.paren = (self.paren + [[d, a, round(g, 3), round(a * self.factor, 3), (v.get("morgen") or [None, None])[1]]])[-60:]
        r = self.paren[-28:]
        if len(r) >= self.i.zon_paren:
            doel = klem(sum(p[2] for p in r) / sum(p[1] for p in r), self.i.zon_min, self.i.zon_max)
            # terugnemen als de correctie op latere dagen slechter was dan geen correctie
            if self._slechter():
                doel = 1.0
            self.factor = round(self.factor + klem(doel - self.factor, -self.i.zon_stap, self.i.zon_stap), 4)
        return True

    def _slechter(self):
        r = [p for p in self.paren[-14:] if abs(p[3] - p[1]) > 1e-6]
        return len(r) >= 7 and sum(abs(p[2] - p[3]) for p in r) > sum(abs(p[2] - p[1]) for p in r)

    def leer_uur(self, t, kwh):
        kwh = getal(kwh)
        if kwh is not None and 0 <= kwh <= 12:
            r = self.uur.setdefault(str(lokaal(t).hour), [])
            r.append(round(kwh, 4))
            del r[:-7]

    def kwartier(self, t, nu):
        """(laag, verwacht, hoog) gemiddeld kW in het kwartier vanaf t."""
        r = self.reeks.get(int(t // 1800 * 1800)) if self.bruikbaar(nu) else None
        if r:
            return [x * self.factor for x in r]
        w = self.uur.get(str(lokaal(t).hour), [])
        if len(w) >= 3:
            return [0.0, min(w), kwantiel(w, .5)]
        return [0.0, 0.0, 0.0]

    def met_meting(self, rijen, gemeten):
        """Stelt opeenvolgende kwartieren (laag, verwacht, hoog; kW) bij met de gemeten opwek (kW).
        De afwijking in het lopende kwartier telt voor zon_meet mee en loopt gelijkmatig af naar nul na zon_meet_s.
        Neemt de verwachte zon af, dan krimpt de bijstelling mee: na zonsondergang komt er geen opwek bij."""
        i, f = self.i, rijen[0][1]
        afwijking, uit = gemeten - f, []
        for n, (laag, midden, hoog) in enumerate(rijen):
            deel = i.zon_meet * max(0.0, 1 - n * KW / i.zon_meet_s)
            d = deel * afwijking * (min(1.0, midden / f) if f > 0 else float(n == 0))
            m = max(0.0, midden + d)
            if d > 0:      # niet boven de hoogste van: hoog scenario en bijgestelde verwachting
                laag, hoog = min(laag + d, m), max(hoog, m)
            elif d < 0:    # niet onder de laagste van: laag scenario en bijgestelde verwachting
                laag, hoog = max(0.0, laag + d, min(laag, m)), max(m, hoog + d)
            uit.append([laag, m, hoog])
        return uit

    def status(self, nu):
        r = self.paren[-28:]
        m = [p for p in r if p[4] is not None]
        return dict(bron="solcast" if self.bruikbaar(nu) else "terugval: laagste opwek van de laatste dagen",
                    ouderdom_s=None if self.ontvangen is None else round(nu - self.ontvangen), factor=self.factor,
                    dagen=len(self.paren), nodig=self.i.zon_paren,
                    fout_vandaag_kwh=round(sum(abs(p[2] - p[1]) for p in r) / len(r), 2) if r else None,
                    fout_gecorrigeerd_kwh=round(sum(abs(p[2] - p[3]) for p in r) / len(r), 2) if r else None,
                    fout_morgen_kwh=round(sum(abs(p[2] - p[4]) for p in m) / len(m), 2) if m else None)

    def bewaar(self):
        return dict(reeks={str(k): v for k, v in self.reeks.items()}, ontvangen=self.ontvangen, vooraf=self.vooraf,
                    paren=self.paren, factor=self.factor, uur=self.uur)

    def laad(self, d):
        self.reeks = {int(k): v for k, v in d.get("reeks", {}).items()}
        self.ontvangen, self.vooraf = d.get("ontvangen"), d.get("vooraf", {})
        self.paren, self.factor, self.uur = d.get("paren", []), d.get("factor", 1.0), d.get("uur", {})
        return self
