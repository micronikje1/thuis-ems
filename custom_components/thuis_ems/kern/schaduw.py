"""Schaduwbedrijf met een denkbeeldige batterij (doel 22).

De beslissingen van dit EMS sturen een batterij die alleen in deze berekening bestaat. Huisvraag, opwek en prijzen
zijn de echte metingen. Zo ontstaat een vergelijking met de regeling die werkelijk stuurt, zonder één opdracht te geven.
De denkbeeldige batterij volgt opdrachten zonder storingen; de uitkomst is dus een berekening en iets te gunstig.
"""
from .aandrijving import LADEN


class Schaduw:
    def __init__(self, inst, soc):
        self.i = inst
        self.kwh = max(0.0, soc / 100 * inst.capaciteit_kwh)
        self.accu = 0.0          # W DC, + is laden
        self.t = None
        self.doel = 0.0
        self.t_doel = 0.0

    @property
    def soc(self):
        return self.kwh / self.i.capaciteit_kwh * 100

    def stap(self, nu):
        """Verwerkt het verstreken tijdvak met het vermogen dat toen gold."""
        if self.t is not None and 0 < nu - self.t <= 120:
            self.kwh = max(0.0, self.kwh + (self.accu - self.i.rustverlies_w) * (nu - self.t) / 3.6e6)
        self.t = nu
        if nu - self.t_doel >= 5:
            self.accu = self.doel

    def opdracht(self, nu, richting, w):
        d = 0.0 if not richting else w if richting == LADEN else -w
        if d != self.doel:
            self.doel, self.t_doel = d, nu

    def vertaal(self, m, ac):
        """Metingen zoals ze zouden zijn met de denkbeeldige batterij in plaats van de echte."""
        if any(m.get(n) is None or m[n][0] is None for n in ("p1", "accu", "soc")):
            return m
        d = ac(self.accu) - ac(m["accu"][0])
        u = dict(m, p1=(m["p1"][0] + d, m["p1"][1]), accu=(self.accu, m["p1"][1]), soc=(round(self.soc), m["soc"][1]))
        for n in (1, 2, 3):
            f = m.get(f"fase{n}")
            if f and f[0] is not None:
                g = f[0] + d / 3
                u[f"fase{n}"] = (g, f[1])
                a, v = m.get(f"stroom{n}"), m.get(f"spanning{n}")
                if a and v and a[0] is not None and v[0]:
                    # het deel van de stroom dat het vermogen niet verklaart, blijft gelijk
                    u[f"stroom{n}"] = (max(0.0, abs(a[0]) - abs(f[0]) / v[0] + abs(g) / v[0]), a[1])
        return u

    def bewaar(self):
        return dict(kwh=round(self.kwh, 4))
