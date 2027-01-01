"""Planner: goedkoopste plan met drie scenario's voor zon en verbruik (doel 1, 5, 6, 8, 9, 10, 12-14, 19).

Terugrekenen over de voorraad E (kWh DC boven de ondergrens). Per kwartier geldt:
- overschot wordt verplicht geladen tot het plafond; netladen kan daar bovenop komen (doel 5, 6);
- ontladen dekt hoogstens het eigen tekort en stopt bij een negatieve volledige afnameprijs (doel 8, 10).
De waarde van later is het kansgewogen gemiddelde van de scenario's; het huidige kwartier krijgt daaruit
twee drempels: de reserve (tot waar ontladen loont) en het laaddoel (tot waar netladen loont).
De drempels blijven juist als het werkelijke verbruik afwijkt van de voorspelling.
"""
from collections import deque
from math import ceil, floor

STAP = 0.1  # kWh DC; tussen de roosterpunten wordt lineair gerekend


def _lees(v, x):
    """Waarde op plaats x (in stappen) met lineaire interpolatie."""
    n = len(v) - 1
    if x <= 0:
        return v[0]
    if x >= n:
        return v[n]
    i = int(x)
    return v[i] + (x - i) * (v[i + 1] - v[i])


def _venster(v, lo, hi):
    """Minimum van v over [lo[j], hi[j]] voor alle j; lo en hi lopen niet terug. Randen geïnterpoleerd."""
    rij, uit, r = deque(), [], 0
    n = len(v) - 1
    for a, b in zip(lo, hi):
        top = min(n, floor(b + 1e-9))
        while r <= top:
            while rij and v[rij[-1]] >= v[r]:
                rij.pop()
            rij.append(r)
            r += 1
        eerste = ceil(a - 1e-9)
        while rij and rij[0] < eerste:
            rij.popleft()
        m = _lees(v, a)
        w = _lees(v, b)
        if w < m:
            m = w
        if rij and v[rij[0]] < m:
            m = v[rij[0]]
        uit.append(m)
    return uit


def _laagste(v, a, b, voorkeur_laag=True):
    """Plaats van het minimum van v op [a, b]."""
    punten = [a, *range(ceil(a), floor(b) + 1), b]
    if not voorkeur_laag:
        punten.reverse()
    best, waar = None, a
    for x in punten:
        y = _lees(v, x)
        if best is None or y < best - 1e-9:
            best, waar = y, x
    return waar


def _dal(v, x, m):
    """Bodem van het dal waarin x ligt: het laagste punt dat dit kwartier haalbaar is (x - m tot x) en van daar
    door zolang het blijft dalen. De waarde van bewaren loopt niet gelijkmatig: bij een andere laadstand kan een lager
    punt liggen dat dit kwartier niet haalbaar is. Zo'n punt mag huisondersteuning niet tegenhouden of afdwingen."""
    n = len(v) - 1
    x = min(max(x, 0.0), float(n))
    onder = max(0.0, x - m)
    r = _laagste(v, onder, x)
    if r >= x - 1e-6:                            # bewaren: ook als de voorraad binnen dit kwartier nog stijgt
        j = floor(r + 1e-6) + 1
        while j <= n and v[j] < _lees(v, r) - 1e-9:
            r, j = float(j), j + 1
    elif r <= onder + 1e-6:                      # gebruiken: door tot waar bewaren meer oplevert
        j = ceil(r) - 1
        while j >= 0 and v[j] <= _lees(v, r) + 1e-9:
            r, j = float(j), j - 1
    return r


class Planner:
    def __init__(self, inst, bms=None, laad_w=None, ontlaad_w=None):
        self.i = inst
        self.n = max(1, round(inst.ruimte_kwh / STAP))
        self.s = inst.ruimte_kwh / self.n
        self.bms = bms or {}
        # AC-gebaseerd rendement in het model; DC-klem op het hoogste vermogen, omgerekend naar voorraad
        deel = inst.eta / inst.omzet_laden
        self.laad_kw = min(inst.max_w, laad_w if laad_w is not None else inst.max_w) / 1000 * deel
        self.ontl_kw = min(inst.max_w, ontlaad_w if ontlaad_w is not None else inst.max_w) / 1000 \
            * inst.omzet_ontladen / inst.eta
        self._bereik = {}

    # ---- laadgrens per laadstand ----
    def _kw(self, soc):
        lim = self.laad_kw
        v, a = self.bms.get("v"), self.bms.get("laad_a")
        if v:
            deel = self.i.eta / self.i.omzet_laden / 1000
            for vanaf, amp in self.i.bms_curve:
                if soc >= vanaf - 1e-9:
                    lim = min(lim, amp * v * deel)
                    break
            if a is not None and a <= self.i.bms_blijvend_a and soc >= self.i.bms_blijvend_soc - 1e-9 \
                    and self.bms.get("soc", 0) >= self.i.bms_blijvend_soc:
                lim = min(lim, a * v * deel)
        return lim

    def bereik(self, h):
        """Hoogste voorraad na h uur laden, vanaf elk roosterpunt (in stappen)."""
        h = round(h, 5)
        if h not in self._bereik:
            uit = []
            for j in range(self.n + 1):
                x, rest = float(j), h
                while x < self.n and rest > 1e-9:
                    kw = self._kw(self.i.bodem + x * self.s / self.i.capaciteit_kwh * 100)
                    if kw <= 0:
                        break
                    stap = min(floor(x + 1e-9) + 1, self.n) - x
                    d = min(stap, kw * rest / self.s)
                    x += d
                    rest -= d * self.s / kw
                uit.append(max(x, uit[-1] if uit else 0.0))
            self._bereik[h] = uit
        return self._bereik[h]

    # ---- één kwartier terug ----
    def _terug(self, q, scen, w, net):
        """Waarde vóór kwartier q bij gegeven waarde w erna."""
        i, s, n = self.i, self.s, self.n
        eta, h, koop = i.eta, q["h"], q["koop"]
        huis, pv = scen
        tekort = huis - pv
        top = self.bereik(h)
        laden = koop / eta + i.slijtage + q["later"]
        netmag = net and not q.get("geen_net")
        if tekort >= 0:
            m = 0.0 if q["vol"] < 0 else min(self.ontl_kw * h, tekort / eta) / s
            a = [koop * eta * j * s + w[j] for j in range(n + 1)]
            links = _venster(a, [max(0.0, j - m) for j in range(n + 1)], range(n + 1))
            uit = [koop * tekort - koop * eta * j * s + links[j] for j in range(n + 1)]
            if netmag:
                b = [laden * j * s + w[j] for j in range(n + 1)]
                rechts = _venster(b, range(n + 1), top)
                for j in range(n + 1):
                    x = koop * tekort - laden * j * s + rechts[j]
                    if x < uit[j]:
                        uit[j] = x
            return uit
        over = -tekort
        lo = [min(j + over * eta / s, top[j]) for j in range(n + 1)]
        if netmag:
            b = [laden * j * s + w[j] for j in range(n + 1)]
            rechts = _venster(b, lo, [max(x, y) for x, y in zip(lo, top)])
        uit = []
        for j in range(n + 1):
            x = (lo[j] - j) * s
            rest = max(0.0, over - x / eta)
            kosten = -q["verkoop"] * rest + i.slijtage * x
            uit.append(kosten + (rechts[j] - laden * lo[j] * s if netmag and rest < 1e-9 else _lees(w, lo[j])))
        return uit

    def _waarden(self, kw, keuze, eind, net):
        """Waardetabellen V[k] voor scenario keuze; V[len] = eindwaarde."""
        v = [None] * (len(kw) + 1)
        v[-1] = eind
        for k in range(len(kw) - 1, 0, -1):
            v[k] = self._terug(kw[k], kw[k]["scen"][keuze], v[k + 1], net)
        return v

    # ---- één stap vooruit ----
    def _stap(self, q, scen, x, w, net):
        """Beste voorraad na dit kwartier vanaf plaats x. Geeft (x_na, zon, net_dc, ontlaad_dc, netto_ac, kosten)."""
        i, s = self.i, self.s
        eta, h, koop = i.eta, q["h"], q["koop"]
        huis, pv = scen
        tekort = huis - pv
        top = _lees(self.bereik(h), x)
        laden = koop / eta + i.slijtage + q["later"]
        netmag = net and not q.get("geen_net")
        zon = 0.0
        if tekort >= 0:
            m = 0.0 if q["vol"] < 0 else min(self.ontl_kw * h, tekort / eta) / s
            a = [koop * eta * j * s + w[j] for j in range(self.n + 1)]
            na = _laagste(a, max(0.0, x - m), x)
            if netmag:
                b = [laden * j * s + w[j] for j in range(self.n + 1)]
                op = _laagste(b, x, top)
                if op > x + 1e-9 and _lees(b, op) - laden * x * s < _lees(a, na) - koop * eta * x * s - 1e-9:
                    na = op
        else:
            na = min(x - tekort * eta / s, top)
            zon = (na - x) * s
            if netmag and na < top - 1e-9 and zon >= -tekort * eta - 1e-9:
                b = [laden * j * s + w[j] for j in range(self.n + 1)]
                na = _laagste(b, na, top)
        dc = (na - x) * s
        ac = tekort + (dc / eta if dc > 0 else dc * eta)
        kosten = (ac * koop if ac > 0 else ac * q["verkoop"]) + i.slijtage * max(0.0, dc)
        return na, zon, max(0.0, dc - zon), max(0.0, -dc), ac, kosten

    # ---- het plan ----
    def plan(self, t, soc, kw, staart_kwh):
        """kw: lijst van aaneengesloten kwartieren met t, h, koop, verkoop, vol, scen (3x (huis, zon) in kWh),
        schatting, geen_net. staart_kwh: gemodelleerd huistekort (AC) in de p17_uren na de horizon."""
        i, s = self.i, self.s
        if not kw:
            raise ValueError("geen kwartier met prijs")
        # bij (vrijwel) gelijke prijs gaat het vroegste kwartier voor: uitstel geeft alleen uitvoeringsrisico
        # het rustverlies van de batterij telt als vaste extra vraag, zolang de batterij in bedrijf is
        for k, q in enumerate(kw):
            q["later"] = k * i.uitstel
            q["huis_pv"] = q["scen"]
            q["scen"] = [(huis + i.rustverlies_w / 1000 * i.eta * q["h"], pv) for huis, pv in q["scen"]]
        soc_c = max(i.bodem, min(i.soc_max, soc))
        x0 = (soc_c - i.bodem) / 100 * i.capaciteit_kwh / s
        bekend = [q["koop"] for q in kw if not q.get("geen_net")] or [q["koop"] for q in kw]
        eindprijs = max(0.0, min(bekend) - i.slijtage) * i.eta
        grens = max(0.0, staart_kwh) / i.eta
        eind = [-eindprijs * min(j * s, grens) for j in range(self.n + 1)]
        tab = [self._waarden(kw, k, eind, True) for k in range(3)]
        p = i.kansen
        gem = [None] + [[sum(p[c] * tab[c][k][j] for c in range(3)) for j in range(self.n + 1)]
                        for k in range(1, len(kw) + 1)]

        def pct(x):
            return i.bodem + x * s / i.capaciteit_kwh * 100

        def drempels(k, x):
            """reserve en laaddoel van kwartier k (in stappen) bij voorraad x aan het begin."""
            q = kw[k]
            w = gem[k + 1]
            a = [q["koop"] * i.eta * j * s + w[j] for j in range(self.n + 1)]
            b = [(q["koop"] / i.eta + i.slijtage + q["later"]) * j * s + w[j] for j in range(self.n + 1)]
            if q["vol"] < 0:
                r = float(self.n)
            else:
                m = max(min(self.ontl_kw * q["h"], max(0.0, huis - pv) / i.eta) for huis, pv in q["scen"]) / s
                r = _dal(a, x, max(m, 1.0))
            return r, 0.0 if q.get("geen_net") else _laagste(b, 0.0, float(self.n))

        # verloop per scenario met dezelfde regels
        def loop(c, net=True, tabel=None):
            x, rijen, tot = x0, [], 0.0
            for k, q in enumerate(kw):
                na, zon, nt, ont, ac, geld = self._stap(q, q["scen"][c], x, (tabel or gem)[k + 1], net)
                rijen.append((q["t"], q["h"], zon, nt, ont, ac, pct(na), geld))
                x = na
                tot += geld
            return rijen, tot - eindprijs * min(x * s, grens), x * s

        paden = [loop(c) for c in range(3)]
        midden = paden[1][0]
        # voorraad aan het begin van elk kwartier, volgens het verwachte verloop
        begin = [x0] + [(r[6] - i.bodem) / 100 * i.capaciteit_kwh / s for r in midden]
        res, doel = drempels(0, x0)
        # netladen nu: alleen als het binnen dit kwartier vanaf de actuele stand loont
        nu = self._stap(kw[0], kw[0]["scen"][1], x0, gem[1], True)
        netladen = nu[2] > 0.02 and doel > x0
        if not netladen:
            doel = 0.0
        later = [r for r in midden[1:] if r[3] > 0.02]
        # vergelijking met en zonder netladen onder gelijke uitgangspunten (doel 6, 20)
        zonder = self._waarden(kw, 1, eind, False)
        met = tab[1]
        k_zonder = self._terug(kw[0], kw[0]["scen"][1], zonder[1], False)
        k_met = self._terug(kw[0], kw[0]["scen"][1], met[1], True)
        basis = [sum((h - z) * (q["koop"] if h > z else q["verkoop"]) for q in kw for h, z in (q["huis_pv"][c],))
                 for c in range(3)]
        tekort = self._tekort(kw, paden, x0)
        prijs = kw[0]["koop"]
        volgend = None
        if len(kw) > 1:
            x1 = begin[1]
            r1, d1 = drempels(1, x1)
            v1 = self._stap(kw[1], kw[1]["scen"][1], x1, gem[2], True)[2] > 0.02 and d1 > x1
            volgend = dict(q0=kw[1]["t"], reserve=round(pct(r1), 2), doel=round(max(pct(d1 if v1 else 0), i.bodem), 2),
                           netladen=v1, prijsversie=kw[1].get("versie"))
        if netladen:
            reden = "netladen: nu goedkoper dan later"
        elif kw[0]["vol"] < 0:
            reden = "ontladen geblokkeerd: negatieve afnameprijs"
        elif later:
            reden = "wachten op goedkoper kwartier"
        elif tekort["oorzaak"] == "laden loont niet":
            reden = "netladen loont niet"
        else:
            reden = "voldoende voorraad"
        return dict(
            ok=True, t=t, prijsversie=kw[0].get("versie"), volgend=volgend, q0=kw[0]["t"], einde=kw[-1]["t"] + 900, kwartieren=len(kw),
            geschat=sum(1 for q in kw if q.get("schatting")), prijs=prijs,
            reserve=round(pct(res), 2), doel=round(max(pct(doel), i.bodem), 2), netladen=netladen,
            net_kwh=round(nu[2], 3) if netladen else 0.0, reden=reden,
            net_later=[dict(t=r[0], kwh=round(r[3], 2)) for r in later][:96],
            reserves=[[kw[k]["t"], round(pct(drempels(k, begin[k])[0]), 1)] for k in range(min(len(kw), 40))],
            tekort=tekort,
            kosten=dict(verwacht=round(sum(p[c] * paden[c][1] for c in range(3)), 4),
                        per_scenario=[round(a[1], 4) for a in paden],
                        zonder_batterij=round(basis[1], 4),
                        zonder_netladen=round(_lees(k_zonder, x0), 4), met_netladen=round(_lees(k_met, x0), 4),
                        eindprijs=round(eindprijs, 4), eindvoorraad=round(paden[1][2], 2)),
            verloop=[[r[0], round(r[3] / r[1] * 1000), round(r[2] / r[1] * 1000), round(r[4] / r[1] * 1000),
                      round(r[6], 1), round(q["koop"], 4), 1 if q.get("schatting") else 0,
                      round(q["huis_pv"][1][0] / r[1] * 1000), round(q["huis_pv"][1][1] / r[1] * 1000)]
                     for r, q in zip(midden, kw)])

    def _tekort(self, kw, paden, x0):
        """Behoefte tot de volgende laadkans en verwacht tekort met oorzaak (doel 9). Gerekend met het
        voorzichtige scenario (lage opwek, hoog verbruik)."""
        i, s = self.i, self.s
        rijen = paden[0][0]
        behoefte, tot = 0.0, kw[-1]["t"] + 900
        for r, q in zip(rijen, kw):
            if r[2] + r[3] > 0.02:
                tot = r[0]
                break
            behoefte += max(0.0, q["scen"][0][0] - q["scen"][0][1]) / i.eta
        kwh, van, eind, vol, blok = 0.0, None, None, False, 0.0
        for r, q in zip(rijen, kw):
            open_ac = max(0.0, r[5]) if r[3] <= 0.02 else 0.0
            if q["vol"] < 0:
                blok += open_ac
                continue
            leeg = r[6] <= i.bodem + 0.3
            vol = vol or r[6] >= i.soc_max - 0.5
            if open_ac > 0.02 and leeg:
                kwh += open_ac
                van = van or r[0]
                eind = r[0] + 900
        oorzaak = "geen"
        if kwh > 0.1:
            later_duurder = any(q["koop"] / i.rendement + i.slijtage < q2["koop"] for a, q in enumerate(kw)
                                for q2 in kw[a + 1:] if van and q2["t"] >= van and q["t"] < van)
            oorzaak = "accuruimte" if vol else "laden loont niet" if not later_duurder else "laadvermogen of onzekerheid"
        return dict(behoefte_kwh=round(behoefte, 2), tot=tot, beschikbaar_kwh=round(x0 * s, 2),
                    tekort_kwh=round(kwh, 2), van=van, eind=eind, oorzaak=oorzaak, prijsblokkering_kwh=round(blok, 2))
