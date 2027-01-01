"""Beslist elke paar seconden over richting en vermogen, volgens de rangorde van doel 4:
1 veiligheid en noodstop, 2 technische grenzen, 3 bedrijfsregels (5, 8, 10), 4 kosten (plan).

Vermogens zijn W DC aan de batterijzijde, tenzij de naam op _ac eindigt. Netvermogen: + is afname.
Balans op één AC-basis (doel 18): rest = P1 - batterij_ac = huis - opwek. rest > 0 is tekort, rest < 0 overschot.
"""
from collections import deque
from math import sqrt

from .aandrijving import LADEN, ONTLADEN
from .basis import kwartier

STANDEN = ("automatisch", "hand", "uit", "vrijgegeven")
P1, OMV = "netmeting", "omvormer"


class Besluit(dict):
    __getattr__ = dict.get


class Regelaar:
    def __init__(self, inst, prijzen):
        self.i, self.prijzen = inst, prijzen
        self.stand = "automatisch"
        self.hand = None                 # {"actie", "w", "tot"}
        self.noodstop = None             # {"t", "oorzaak"}; blijft over een herstart bewaard
        self.modus, self.sinds, self.nul_t = "rust", 0.0, None
        self.rest_hist = deque(maxlen=6)
        self.fase_hist = deque(maxlen=60)  # belasting per fase bij elke nieuwe fasewaarde, zie _fasen
        self.fase_t = None               # tijdstippen van de negen fasewaarden bij de laatste verwerking
        self.rest = None
        self.reserve_oud = None          # laatste geldige plan, terugval voor de reserve
        self.p1_t = None
        self.w = 0.0

    # ---- bediening ----
    def zet_noodstop(self, nu, oorzaak):
        if not self.noodstop:
            self.noodstop = dict(t=nu, oorzaak=oorzaak)

    def reset_noodstop(self, uit_bevestigd, blokkade):
        """Reset alleen als de stop is bevestigd en geen veiligheidsblokkering meer actief is."""
        if not self.noodstop:
            return "geen noodstop actief"
        if blokkade:
            return "geweigerd: " + blokkade
        if not uit_bevestigd:
            return "geweigerd: stop nog niet bevestigd"
        self.noodstop = None
        return "opgeheven"

    def zet_hand(self, nu, actie, w, duur_s):
        if actie not in (LADEN, ONTLADEN, "rust"):
            raise ValueError("handactie: laden, ontladen of rust")
        if not 60 <= duur_s <= self.i.hand_max_s:
            raise ValueError(f"handbediening vraagt een duur van 1 tot {self.i.hand_max_s / 60:.0f} minuten")
        self.hand = dict(actie=actie, w=min(max(0.0, float(w)), self.i.max_w), tot=nu + duur_s)
        self.stand = "hand"

    # ---- metingen ----
    def _keur(self, nu, m):
        """Geeft de ontbrekende of te oude bronnen."""
        i, fout = self.i, {}
        def te_oud(naam, grens, *velden):
            for v in velden:
                x = m.get(v)
                if x is None or x[0] is None:
                    fout[naam] = f"{v} ontbreekt"
                elif nu - x[1] > grens or x[1] - nu > 5:
                    fout[naam] = f"{v} is {nu - x[1]:.0f} s oud (grens {grens:.0f} s)"
        te_oud(P1, i.oud_p1_stop, "p1")
        te_oud(OMV, i.oud_omvormer, "accu", "soc")
        te_oud("fasemeting", i.oud_fase, *(f"{s}{n}" for s in ("fase", "spanning", "stroom") for n in (1, 2, 3)))
        te_oud("BMS-grens", i.oud_bms, "bms_v", "bms_laad_a", "bms_ontlaad_a")
        te_oud("temperatuur", i.oud_temp, "temp")
        te_oud("opwekmeting", i.oud_pv, "pv")
        # metingen die samen de energiebalans vormen, horen bij hetzelfde moment
        for bron, v in ((OMV, "accu"), ("opwekmeting", "pv")):
            if P1 not in fout and bron not in fout and abs(m["p1"][1] - m[v][1]) > i.verschil:
                fout[bron] = f"{v} en netmeting liggen {abs(m['p1'][1] - m[v][1]):.0f} s uit elkaar (grens {i.verschil:.0f} s)"
        if OMV not in fout and not 0 <= m["soc"][0] <= 100:
            fout[OMV] = "laadstand buiten 0-100%"
        # onmogelijke waarden
        for bron, v, laag, hoog in ((P1, "p1", -25000, 25000), (OMV, "accu", -12000, 12000), ("opwekmeting", "pv", 0, 20000),
                                    ("temperatuur", "temp", -30, 100)):
            if bron not in fout and not laag <= m[v][0] <= hoog:
                fout[bron] = f"{v} {m[v][0]:g} is onmogelijk"
        if "BMS-grens" not in fout and not (300 <= m["bms_v"][0] <= 500 and m["bms_laad_a"][0] >= 0 and m["bms_ontlaad_a"][0] >= 0):
            fout["BMS-grens"] = "waarde onmogelijk"
        if "fasemeting" not in fout:
            if any(not 200 <= m[f"spanning{n}"][0] <= 260 for n in (1, 2, 3)):
                fout["fasemeting"] = "spanning onmogelijk"
            elif any(abs(m[f"stroom{n}"][0]) > 100 for n in (1, 2, 3)):
                fout["fasemeting"] = "stroom onmogelijk"
            elif P1 not in fout and all(abs(m["p1"][1] - m[f"fase{n}"][1]) < 3 for n in (1, 2, 3)) \
                    and abs(sum(m[f"fase{n}"][0] for n in (1, 2, 3)) - m["p1"][0]) > max(400, .1 * abs(m["p1"][0])):
                fout["fasemeting"] = "som van de fasen past niet bij de netmeting"
        return fout

    def ac(self, dc):
        return dc / self.i.omzet_laden if dc > 0 else dc * self.i.omzet_ontladen

    def _balans(self, nu, m, aandr):
        """rest = huis - opwek (W AC), uit de netmeting en het batterijvermogen op hetzelfde moment."""
        p1, tp = m["p1"]
        if self.p1_t == tp:
            return
        self.p1_t = tp
        if aandr.onrust(tp) and self.rest is not None:
            # rond een herstart levert de batterij iets tussen nul en de opdracht: de vorige waarde blijft staan,
            # begrensd tot wat bij deze netmeting nog mogelijk is. Zo daalt de opdracht direct als het verbruik wegvalt.
            w = self.ac(aandr.w if aandr.richting == LADEN else -aandr.w)
            laag, hoog = p1 - max(0.0, w), p1 - min(0.0, w)
            self.rest = max(laag, min(hoog, self.rest))
            self.rest_hist.append((tp, self.rest))
            return
        b, afw = aandr.verwacht(tp, m.get("accu"))
        ac = self.ac(b)
        self.afwijkend = afw
        self.rest_hist.append((tp, p1 - ac))
        self.rest = p1 - ac

    def _fasen(self, m, aandr):
        """Belasting per fase zonder batterij, voor laden en voor ontladen. Elke nieuwe waarde telt direct, ook als andere
        waarden nog van een eerder telegram zijn: een actuele overschrijding gaat altijd voor op een oudere meting."""
        v = [m.get(f"{s}{n}") for s in ("fase", "spanning", "stroom") for n in (1, 2, 3)]
        if any(x is None or x[0] is None for x in v):
            return
        merk = tuple(x[1] for x in v)
        if merk == self.fase_t:                          # geen enkele waarde is vernieuwd
            return
        self.fase_t = merk
        a_max = self.i.fase_a * self.i.fase_deel
        w = self.ac(aandr.w if aandr.richting == LADEN else -aandr.w) / 3
        oud = self.fase_hist[-1]["rest"] if self.fase_hist else None
        r = dict(t=max(merk), rest=[], laden=[], ontladen=[], ruimte=[], u=[], f=[], a=[], samen=[])

        def batterij(t):
            """Laagste en hoogste batterijvermogen op deze fase op tijdstip t (W AC); rond een herstart is dat onbekend."""
            if oud and aandr.onrust(t):
                return min(0.0, w), max(0.0, w)
            x = self.ac(aandr.verwacht(t, m.get("accu"))[0]) / 3
            return x, x

        for n in range(3):
            (f, tf), (u, _), (i, ti) = v[n], v[n + 3], v[n + 6]
            i, tot, p = abs(i), abs(i) + self.i.fase_stap, abs(f) / u
            laag, hoog = batterij(tf)
            rest = max(f - hoog, min(f - laag, oud[n])) if oud else f - laag          # buiten een herstart is laag gelijk aan hoog
            # Stroom die het vermogen niet verklaart (blindstroom, vervorming, afkappen op hele ampères) gaat van de ruimte af:
            # als vaste stroom en haaks op het vermogen; de strengste van de twee telt. Zijn
            # vermogen en stroom niet uit hetzelfde telegram, of is er minder stroom dan het vermogen vraagt, dan geldt de
            # laatst bekende waarde.
            if abs(tf - ti) <= 2 and tot >= p - .5:
                ruimte = min(a_max - max(0.0, tot - p), sqrt(max(0.0, a_max ** 2 - max(0.0, tot ** 2 - p ** 2))))
                samen = tot <= p + self.i.fase_stap + self.i.fase_blind
            else:
                ruimte, samen = self.fase_hist[-1]["ruimte"][n] if self.fase_hist else a_max - self.i.fase_stap, False
            rl = ro = rest
            if not samen:
                # De richting van de stroom is onbekend: bij laden telt hij als afname, bij ontladen als teruglevering, met de
                # batterij op het tijdstip van de stroom. Ook het vermogen telt; de strengste van de twee bepaalt de grens.
                il, ih = batterij(ti)
                x = (tot - a_max + ruimte) * u
                rl, ro = max(f - laag, x - il), min(f - hoog, -x - ih)
            for k, x in zip(("rest", "laden", "ontladen", "ruimte", "u", "f", "a", "samen"), (rest, rl, ro, ruimte, u, f, i, samen)):
                r[k].append(x)
        self.fase_hist.append(r)

    # ---- technische grenzen (niveau 2) ----
    def grenzen(self, nu, m, fout):
        i = self.i
        soc = m["soc"][0]
        grens = f"{i.max_w:,.0f} W".replace(",", ".")
        lad, ont = [(grens, i.max_w)], [(grens, i.max_w)]
        if soc >= i.soc_max:
            lad.append((f"laadstand {soc:g}% op of boven {i.soc_max:g}%", 0))
        if soc <= i.soc_min:
            ont.append((f"laadstand {soc:g}% op of onder {i.soc_min:g}%", 0))
        if "BMS-grens" in fout:
            lad.append(("BMS-grens onbekend", 0))
            ont.append(("BMS-grens onbekend", 0))
        else:
            v = m["bms_v"][0]
            lad.append((f"BMS {m['bms_laad_a'][0]:g} A", m["bms_laad_a"][0] * v))
            ont.append((f"BMS {m['bms_ontlaad_a'][0]:g} A", m["bms_ontlaad_a"][0] * v))
        if "temperatuur" in fout:
            lad.append(("temperatuur onbekend", 0))
            ont.append(("temperatuur onbekend", 0))
        else:
            t = m["temp"][0]
            for lijst, nul in ((lad, i.temp_nul_laden), (ont, i.temp_nul_ontladen)):
                deel = i.temp_deel(t, nul)
                if deel < 1:
                    lijst.append((f"temperatuur {t:g} °C", i.max_w * deel))
        overbelast, vol = None, set()
        if "fasemeting" in fout:
            # zonder fasemeting is geen enkele opdracht aantoonbaar veilig (doel 11); dat gaat voor doel 5 en 9
            lad.append(("geen geldige fasemeting", 0))
            ont.append(("geen geldige fasemeting", 0))
        else:
            recent = [r for r in self.fase_hist if r["t"] >= nu - i.fase_kijk_s] or [self.fase_hist[-1]]
            for n in range(3):
                # laden vergroot de afname en ontladen de teruglevering van elke fase, elk met een derde
                lad.append((f"fase {n + 1}", max(0.0, min(3 * (r["ruimte"][n] * r["u"][n] - r["laden"][n]) for r in recent)) * i.omzet_laden))
                ont.append((f"fase {n + 1}", max(0.0, min(3 * (r["ruimte"][n] * r["u"][n] + r["ontladen"][n]) for r in recent)) / i.omzet_ontladen))
                for r in recent:
                    # 25 A of meer: 0 W in de richting die deze fase verder belast; de andere richting ontlast haar.
                    # Hoort het vermogen niet bij deze stroom, dan is de richting onbekend: 0 W in beide richtingen
                    f, p, a = r["f"][n], abs(r["f"][n]) / r["u"][n], r["a"][n]
                    if max(p, a) < i.fase_a:
                        continue
                    for q, lijst, belast in ((LADEN, lad, f > 0), (ONTLADEN, ont, f <= 0)):
                        if belast or a >= i.fase_a and not r["samen"][n]:
                            vol.add(q)
                            lijst.insert(0, (f"fase {n + 1} op {max(p, a):.0f} A", 0))
                r = self.fase_hist[-1]
                x = abs(r["rest"][n]) / r["u"][n] + max(0.0, r["a"][n] - abs(r["f"][n]) / r["u"][n])
                if x > i.fase_a:
                    overbelast = f"fase {n + 1}: {x:.1f} A zonder batterij"
        return min(lad, key=lambda x: x[1]), min(ont, key=lambda x: x[1]), overbelast, vol

    # ---- plan (niveau 4) ----
    def _plan(self, nu, plan):
        """(reserve %, laaddoel %, netladen, bron). Zonder geldig plan: laatst bekende reserve, daarna de ondergrens."""
        i, k = self.i, kwartier(nu)
        if plan and plan.get("ok") and 0 <= nu - plan["t"] <= i.plan_geldig_s:
            self.reserve_oud = (plan["t"], dict(map(tuple, plan["reserves"])))
            v = plan if plan["q0"] == k else plan.get("volgend") if (plan.get("volgend") or {}).get("q0") == k else None
            if v:
                r = self.prijzen.rij.get(k)
                zelfde = r is not None and r["versie"] == v.get("prijsversie", r["versie"])
                return v["reserve"], v["doel"], bool(v["netladen"]) and zelfde, "plan"
        if self.reserve_oud and nu - self.reserve_oud[0] <= i.reserve_geldig_s and k in self.reserve_oud[1]:
            return self.reserve_oud[1][k], None, False, "laatste geldige reserve"
        return i.bodem, None, False, "geen plan"

    def prijsblokkade(self, nu):
        """Doel 10. Kijkt 15 s vooruit: de batterij is dan al gestopt als het negatieve kwartier begint."""
        for t in (nu, nu + 15):
            r = self.prijzen.rij.get(kwartier(t))
            if r and r["bron"] != "schatting" and r["vol"] < 0:
                return f"negatieve afnameprijs {r['vol']:.4f} euro/kWh"
        return None

    # ---- besluit ----
    def beslis(self, nu, m, plan, aandr, blokkade=None):
        i = self.i
        b = Besluit(t=nu, richting=None, w=0, zon_w=0, net_w=0, niveau=4, reden="", gevraagd_w=0, toegestaan_w=0,
                    beperking=None, volhouden=False, soort=None)
        if self.stand == "hand" and (not self.hand or nu >= self.hand["tot"]):
            self.stand, self.hand = "automatisch", None
            b["hand_klaar"] = True
        fout = self._keur(nu, m)
        b["fout"] = fout
        if self.noodstop:
            return self._rust(nu, b, 1, "noodstop: " + self.noodstop["oorzaak"], True)
        if blokkade:
            return self._rust(nu, b, 1, blokkade, True)
        if self.stand == "vrijgegeven":
            return self._rust(nu, b, 3, "vrijgegeven: dit EMS geeft geen opdrachten", True)
        for naam in (P1, OMV):
            if naam in fout:
                return self._rust(nu, b, 1, "geen geldige meting: " + fout[naam], True)
        self._balans(nu, m, aandr)
        rest, soc = self.rest, m["soc"][0]
        huis = rest + (m["pv"][0] if "opwekmeting" not in fout else 0)
        if rest < i.balans_min_w - 9000 or huis > i.balans_max_w:
            return self._rust(nu, b, 1, f"energiebalans onmogelijk (huisverbruik {huis:.0f} W)", True)
        self._fasen(m, aandr)
        if "fasemeting" not in fout and (not self.fase_hist or nu - self.fase_hist[-1]["t"] > i.oud_fase):
            fout["fasemeting"] = "nog geen fasemeting verwerkt"
        (naam_l, max_l), (naam_o, max_o), overbelast, vol = self.grenzen(nu, m, fout)
        b.update(rest_w=round(rest), max_laden_w=round(max_l), max_ontladen_w=round(max_o), grens_laden=naam_l,
                 grens_ontladen=naam_o, overbelast=overbelast)
        oud_p1 = nu - m["p1"][1] > i.oud_p1

        # werkelijk opwekoverschot (doel 5): nooit meer dan de gemeten opwek, dus ontladen telt niet als overschot
        over = max(0.0, -rest)
        if "opwekmeting" not in fout:
            over = min(over, max(0.0, m["pv"][0]))
        elif self.modus == ONTLADEN:
            over = 0.0
        b["overschot_w"] = round(over)
        zon = over * i.omzet_laden
        zon_aan = over > (10 if self.modus == LADEN and self.w > i.houd_w else i.drempel_w)

        reserve, doel, netladen, bron = self._plan(nu, plan)
        b.update(reserve=reserve, laaddoel=doel, planbron=bron)
        hand = self.hand if self.stand == "hand" else None
        auto = self.stand == "automatisch"
        herstel = i.herstel_laden and self.stand != "vrijgegeven" and \
            (soc <= i.soc_min or (self.modus == LADEN and self.soort == "herstel"
                                  and (soc < i.herstel_tot or nu - self.herstel_t < i.herstel_min_s)))

        # ---- laden ----
        net, soort = 0.0, None
        if hand and hand["actie"] == LADEN:
            net, soort = hand["w"], "hand"
        elif auto and netladen and doel is not None:
            loopt = self.modus == LADEN and self.soort == "net"
            if soc < doel - (0 if loopt else i.hyst_soc):
                net, soort = i.max_w, "net"
        if herstel and net < i.herstel_w:
            net, soort = i.herstel_w, "herstel"
            if self.soort != "herstel":
                self.herstel_t = nu
        if "fasemeting" in fout:
            net, soort = 0.0, None        # uit het net laden alleen als de ruimte per fase bekend is
        if (zon_aan or net > 0) and soc < i.soc_max:
            vraag = min(i.max_w, zon + net if soort != "net" else i.max_w)
            w = min(vraag, max_l)
            if soort == "net" and self.modus == LADEN and w < i.houd_w and naam_l.startswith("fase") and not overbelast and LADEN not in vol:
                # laden loopt al en de fase zit tussen 23,75 en 25 A: schakelaar aan laten op 10 W (0,015 A per fase)
                w = i.houd_w
            if w >= i.stap_w:
                if soort == "net" and self.modus == LADEN and w > self.w > 0:
                    w = self.w + .5 * (w - self.w) if naam_l.startswith("fase") else w
                if oud_p1 and self.modus == LADEN:
                    w = min(w, self.w)
                zon_deel = min(zon, w)
                b.update(gevraagd_w=round(vraag), toegestaan_w=round(max_l), zon_w=round(zon_deel), net_w=round(w - zon_deel),
                         beperking=naam_l if w < vraag - 1 else None, volhouden=soort == "net" and i.netladen_volhouden, soort=soort or "zon")
                reden = {"net": "gepland netladen", "herstel": f"bijladen op de ondergrens van {i.soc_min:g}%", "hand": "handbediening: laden"}.get(soort)
                reden = " + ".join(x for x in ("overschot laden" if zon_aan else None, reden) if x)
                return self._zet(nu, b, LADEN, w, 2 if soort == "herstel" else 3 if zon_aan or soort == "hand" else 4, reden, soort or "zon")
            b["beperking"] = naam_l

        # ---- ontladen ----
        blok = self.prijsblokkade(nu)
        b["prijsblokkade"] = blok
        stop = max(i.bodem, reserve) if auto else i.bodem
        loopt = self.modus == ONTLADEN
        mag, niveau, waarom = True, 4, ""
        if max_o <= 0:
            mag, niveau, waarom = False, 2, naam_o
        elif blok:
            mag, niveau, waarom = False, 3, blok
        elif self.stand == "uit" or (hand and hand["actie"] != ONTLADEN):
            mag, niveau, waarom = False, 3, "stand laat alleen overschotladen toe"
        elif soc <= stop or (not loopt and soc < stop + 1):
            mag, waarom = False, f"laadstand {soc:g}% bij reserve {stop:.1f}% ({bron})"
        if mag:
            tekort = rest - i.importmarge_w
            vraag = max(0.0, tekort) / i.omzet_ontladen
            if hand:
                vraag = min(vraag, hand["w"])
            w = min(vraag, max_o)
            if loopt and w > self.w:
                if i.stijging_bevestigen and len(self.rest_hist) > 1:
                    # alleen het deel van de stijging dat ook in de vorige netmeting zat; halveert korte teruglevering
                    w = max(self.w, min(w, max(0.0, self.rest_hist[-2][1] - i.importmarge_w) / i.omzet_ontladen))
                w = self.w + i.demping * (w - self.w)
                if oud_p1:
                    w = self.w
            elif not loopt:
                w *= i.demping
            onbekend = self.prijzen.rij.get(kwartier(nu)) is None or self.prijzen.rij[kwartier(nu)]["bron"] == "schatting"
            b.update(gevraagd_w=round(vraag), toegestaan_w=round(max_o), beperking=naam_o if vraag > max_o + 1 else None)
            reden = "handbediening: huisondersteuning" if hand else \
                "prijs onbekend: huisondersteuning als terugval" if onbekend else "huisondersteuning"
            if rest > i.drempel_w:
                self.nul_t = None
                return self._zet(nu, b, ONTLADEN, w, 4, reden, "huis")
            if loopt:
                self.nul_t = self.nul_t or nu
                # zonder tekort hoogstens 20 s op 10 W: een meetfout mag niet steeds een stop geven (doel 8 en 15)
                duur = i.vasthouden_s if rest > i.houd_w else min(20.0, i.vasthouden_s)
                if nu - self.nul_t < duur:
                    b["wacht_s"] = round(duur - nu + self.nul_t)
                    return self._zet(nu, b, ONTLADEN, max(i.houd_w, min(w, rest)), 4, "vrijwel geen huistekort, opdracht op 10 W", "huis")
            waarom = "geen huistekort"
        # laden kort op nul houden bij wisselende opwek, zolang ontladen niet nodig is
        if self.modus == LADEN and self.soort == "zon" and soc < i.soc_max and max_l > 0 and (not mag or rest <= i.drempel_w or nu - (self.nul_t or nu) < 20):
            self.nul_t = self.nul_t or nu
            if nu - self.nul_t < i.vasthouden_s:
                b["wacht_s"] = round(i.vasthouden_s - nu + self.nul_t)
                return self._zet(nu, b, LADEN, i.houd_w, 3, "overschot weg, opdracht op 10 W", "zon", houd_nul=True)
        return self._rust(nu, b, niveau, waarom)

    soort = None
    herstel_t = 0.0
    afwijkend = False

    def _zet(self, nu, b, richting, w, niveau, reden, soort, houd_nul=False):
        s = self.i.stap_w
        w = max(0.0, w)
        # naar beneden afronden; alleen zonneladen naar boven, zodat geen overschot blijft liggen
        w = min(self.i.max_w, -(-w // s) * s) if soort == "zon" else w // s * s
        if soort == "zon" and not houd_nul:
            w = min(w, b["toegestaan_w"] // s * s)
        if richting != self.modus:
            self.modus, self.sinds, self.nul_t = richting, nu, None
        elif not houd_nul and richting == LADEN:
            self.nul_t = None
        self.soort, self.w = soort, w
        b.update(richting=richting, w=int(w), niveau=niveau, reden=reden)
        return b

    def _rust(self, nu, b, niveau, reden, direct=False):
        if self.modus != "rust":
            self.modus, self.sinds, self.nul_t = "rust", nu, None
        self.soort, self.w = None, 0.0
        b.update(richting=None, w=0, niveau=niveau, reden=reden)
        return b

    def bewaar(self):
        return dict(stand=self.stand, hand=self.hand, noodstop=self.noodstop)

    def laad(self, d):
        """Alleen stand, handbediening met eindtijd en een vergrendelde noodstop blijven bewaard; geen opdracht."""
        s = d.get("stand")
        self.stand = s if s in STANDEN else "automatisch"
        self.hand, self.noodstop = d.get("hand"), d.get("noodstop")
        return self
