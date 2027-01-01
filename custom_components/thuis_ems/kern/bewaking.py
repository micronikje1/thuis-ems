"""Meldingen met oorzaak, tijdvak, gevolg en herstel; afwijkingen in kWh per dag (doel 8, 9, 20)."""
from .basis import dag, lokaal


class Bewaking:
    def __init__(self):
        self.actief = {}     # code -> dict(tekst, sinds, kritiek)
        self.log = []        # laatste gebeurtenissen
        self.dag = None
        self.som = {}
        self.vorige = {}
        self.loopt = {}

    def meld(self, nu, code, tekst, gevolg="", actie="", kritiek=False, na_s=0):
        """Zet of ververst een melding. Geeft een bericht bij een nieuwe of inhoudelijk gewijzigde afwijking."""
        a = self.actief.get(code)
        if a is None:
            a = self.actief[code] = dict(tekst=tekst, gevolg=gevolg, actie=actie, sinds=nu, kritiek=kritiek, gemeld=False)
        a.update(tekst=tekst, gevolg=gevolg, actie=actie, gezien=nu)
        if not a["gemeld"] and nu - a["sinds"] >= na_s:
            a["gemeld"] = True
            self._log(nu, code, tekst)
            return [dict(code=code, titel="Thuis EMS", tekst=" ".join(x for x in (tekst + ".", gevolg, actie) if x),
                         kritiek=kritiek, herstel=False)]
        return []

    def klaar(self, nu, code):
        a = self.actief.pop(code, None)
        if not a or not a["gemeld"]:
            return []
        duur = nu - a["sinds"]
        t = f"hersteld na {duur / 60:.0f} min: {a['tekst']}" if duur >= 90 else f"hersteld na {duur:.0f} s: {a['tekst']}"
        self._log(nu, code, t)
        return [dict(code=code, titel="Thuis EMS", tekst=t, kritiek=False, herstel=True)]

    def toestand(self, nu, code, waar, tekst="", **k):
        return self.meld(nu, code, tekst, **k) if waar else self.klaar(nu, code)

    def _log(self, nu, code, tekst):
        self.log = (self.log + [[round(nu), code, tekst]])[-200:]

    def noteer(self, nu, soort, tekst):
        """Belangrijke beslissing in het logboek; alleen bij verandering."""
        if self.vorige.get(soort) != tekst:
            self.vorige[soort] = tekst
            self._log(nu, soort, tekst)

    # ---- afwijkingen in kWh ----
    def meet(self, nu, dt, naam, w):
        """Telt een afwijking (W) op tot kWh per dag, met langste duur en piek."""
        d = dag(nu)
        if d != self.dag:
            self.dag, self.som = d, {}
        r = self.som.setdefault(naam, dict(kwh=0.0, duur_s=0.0, langste_s=0.0, piek_w=0, aantal=0))
        if w > 0:
            if naam not in self.loopt:
                self.loopt[naam] = nu - dt
                r["aantal"] += 1
            r["kwh"] += w * dt / 3.6e6
            r["duur_s"] += dt
            r["piek_w"] = max(r["piek_w"], round(w))
            r["langste_s"] = max(r["langste_s"], nu - self.loopt[naam])
        else:
            self.loopt.pop(naam, None)
        return r

    def status(self):
        return dict(aantal=sum(v["gemeld"] for v in self.actief.values()),      # zonder wat nog in de wachttijd zit
                    actief=[dict(code=k, tekst=v["tekst"], gevolg=v["gevolg"], actie=v["actie"], kritiek=v["kritiek"],
                                 sinds=lokaal(v["sinds"]).isoformat(timespec="seconds"))
                            for k, v in sorted(self.actief.items(), key=lambda x: not x[1]["kritiek"]) if v["gemeld"]],
                    vandaag={k: {a: round(b, 4) for a, b in v.items()} for k, v in self.som.items()})

    def bewaar(self):
        return dict(log=self.log, dag=self.dag, som=self.som)

    def laad(self, d):
        self.log, self.dag, self.som = d.get("log", []), d.get("dag"), d.get("som", {})
        return self
