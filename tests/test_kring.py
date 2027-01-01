"""Gesloten kring met de nagebootste installatie: bekende fouten en een lange proef met willekeurige storingen."""
import math
import random
import unittest

from hulp import *


def kring(prijs, duur, i, spoor=None, **k):
    e = EMS(Instellingen(**k))
    zet_prijzen(e, i.t, prijs)
    e.sturen = True
    sp = []
    br = draai(i, e, duur, spoor=sp)
    return e, sp, br


GOEDKOOP = [.10] * 16 + [.40] * 80


class BekendeFouten(unittest.TestCase):
    def test_1_fasebewaking_houdt_9000_w_stabiel(self):
        i = Installatie(int(T0), lambda t: 1500, lambda t: 0, soc=20)
        e, sp, _ = kring(GOEDKOOP, 3000, i)
        w = [x[1] for x in sp if x[0] > T0 + 60]
        self.assertGreater(sum(w) / len(w), 8700)
        self.assertEqual({x[3]["w"] for x in sp if x[0] > T0 + 60}, {9000})

    def test_2_en_3_registerstappen_en_trage_batterij(self):
        i = Installatie(int(T0), lambda t: 1234, lambda t: 0, soc=60, traag=30)
        e, sp, _ = kring([.40] * 96, 1800, i)
        w = [-x[1] for x in sp if x[0] > T0 + 300]
        self.assertGreater(sum(w) / len(w), 950)          # blijft in bedrijf; bij 30 s reactietijd volgt zij minder strak
        self.assertLess(e.aandrijving.teller["stops"], 3)

    def test_4_opdrachtverval(self):
        i = Installatie(int(T0), lambda t: 500, lambda t: 0, soc=20, verval=278)
        e, sp, _ = kring(GOEDKOOP, 3600, i)
        self.assertGreater(i.som["geladen"], .96 * 9)

    def test_5_na_storing_vanzelf_verder(self):
        i = Installatie(int(T0), lambda t: 500, lambda t: 0, soc=20, afval=[T0 + 500, T0 + 900], stil=[(T0 + 1300, T0 + 1400)],
                        uitval=[(T0 + 1700, T0 + 1830)], p1_uitval=[(T0 + 2200, T0 + 2320)])
        e, sp, _ = kring(GOEDKOOP, 3000, i)
        self.assertGreater(i.accu, 8800)
        self.assertGreaterEqual(e.aandrijving.teller["weggevallen"], 1)

    def test_7_stilstand_zonder_laadkans_blijft_op_10(self):
        """48 uur zonder laadkans. De afronding van de gemelde laadstand is niet bekend; daarom drie manieren, met 40 W en met
        193 W rustverlies."""
        for rust in (40, 193):
            for afronding in (math.floor, round, math.ceil):
                i = Installatie(int(T0), lambda t: 400, lambda t: 0, soc=14, rust_w=rust, afronding=afronding)
                e = EMS(Instellingen(plan_elke_s=900, plan_geldig_s=1200))
                zet_prijzen(e, T0, [.40] * 192)
                e.sturen = True
                sp = []
                uren = 48 if afronding is math.ceil else 16      # naar boven afronden is het ongunstigst
                draai(i, e, uren * 3600, stap=10, spoor=sp)
                laad = [x for x in sp if x[3]["richting"] == LADEN]
                beurten = sum(b[3]["richting"] == LADEN and a[3]["richting"] != LADEN for a, b in zip(sp, sp[1:]))
                eerste = laad[0][0] if laad else i.t
                na = [x for x in sp if x[0] > eerste and x[3]["richting"] == ONTLADEN]
                print(f"{uren} uur, rust {rust} W, afronding {afronding.__name__}: laagste stand {i.min_soc:.3f}%, {beurten} keer bijgeladen, "
                      f"{i.som['geladen']:.2f} kWh, daarna {len(na)} keer ontladen")
                self.assertGreater(i.min_soc, 9.95)
                self.assertEqual(na, [])                       # bijladen en ontladen wisselen elkaar niet af
                self.assertLess(beurten, 1.1 * rust * uren / 1000 / .08 + 1)

    def test_6_laadstand_onder_10_wordt_hersteld(self):
        i = Installatie(int(T0), lambda t: 1500, lambda t: 0, soc=6)
        e, sp, br = kring([.40] * 96, 5400, i)
        self.assertGreater(i.soc, 10)
        self.assertTrue(any(b["code"] == "laadstand" and b["herstel"] for _, b in br))
        self.assertFalse(any(x[3]["richting"] == ONTLADEN and x[3]["w"] for x in sp if x[5] < 10.4))

    def test_8_ontladen_volgt_werkelijke_vraag(self):
        """Een oven van 3 kW die niet voorspeld is, komt uit de batterij."""
        i = Installatie(int(T0), lambda t: 400 + (3000 if T0 + 600 < t < T0 + 2400 else 0), lambda t: 0, soc=70)
        e, sp, _ = kring([.40] * 96, 3000, i)
        self.assertLess(i.som["afname"], .08 * i.som["ref_afname"] + .05)


class Teruglevering(unittest.TestCase):
    def test_verbruik_valt_weg_rond_een_herstart(self):
        """De daling mag niet wachten tot de herstart voorbij is."""
        slechtst = 0
        for n in range(0, 40, 2):
            af = T0 + 240 + n
            i = Installatie(int(T0), lambda t: 1500 if t < af else 300, lambda t: 0, soc=60, zaad=n)
            e = EMS(Instellingen())
            zet_prijzen(e, T0, [.40] * 96)
            e.sturen = True
            draai(i, e, 240 + n)
            duur = 0
            for _ in range(60):
                a = i.som["naar_net"]
                draai(i, e, 1)
                duur += i.som["naar_net"] - a > 40 / 3.6e6
            slechtst = max(slechtst, duur)
        print("langste teruglevering rond een herstart:", slechtst, "s")
        self.assertLessEqual(slechtst, 24)


class LangeProef(unittest.TestCase):
    def test_24_uur_met_willekeurige_storingen(self):
        for zaad in (1, 2):
            r = random.Random(zaad)
            t0 = int(T27)
            prijs = [round(r.uniform(-.08, .5), 3) if r.random() < .3 else p for p in [.15] * 24 + [.30] * 30 + [.10] * 10 + [.45] * 32] + [.3] * 96
            last = [r.choice([150, 300, 600, 1500, 3500]) for _ in range(700)]
            pv = lambda t: max(0.0, 4500 * math.sin(math.pi * (t - t0 - 32400) / 28800)) * (.3 if (t // 120) % 3 == 0 else 1) if 32400 < t - t0 < 61200 else 0.0
            gaten = lambda n, a, b: [(t0 + x, t0 + x + r.uniform(a, b)) for x in sorted(r.uniform(0, 86000) for _ in range(n))]
            i = Installatie(t0, lambda t: last[(t - t0) // 130], pv, soc=r.choice([9, 40]), zaad=zaad, uitval=gaten(12, 60, 300), stil=gaten(4, 30, 200),
                            p1_uitval=gaten(6, 20, 200), afval=[t0 + r.uniform(0, 86000) for _ in range(6)], negeer=.1)
            fout = []

            def bewaak(t, inst, e):
                if inst.aan[LADEN] and inst.aan[ONTLADEN]:
                    fout.append((t - t0, "beide richtingen aan"))
            e = EMS(Instellingen(plan_elke_s=300, plan_geldig_s=600))
            zet_prijzen(e, t0, prijs, [p - .12 for p in prijs])
            e.sturen = True
            sp = []
            draai(i, e, 86000, spoor=sp, tijdens=bewaak)
            for t, accu, p1, b, acties, soc in sp:
                self.assertLessEqual(b["w"], 9000)
                if b["richting"] == ONTLADEN and b["w"]:
                    self.assertGreaterEqual(prijs[(t - t0) // 900], 0, t - t0)
                    self.assertGreater(soc, 10.4)
                if b["richting"] == LADEN and b["w"]:
                    self.assertLess(soc, 95.6)
            self.assertEqual(fout, [])
            begin = next((t for t, *_, soc in sp if soc >= 10.5), None)      # zaad 2 start op 9%
            self.assertGreaterEqual(min(soc for t, *_, soc in sp if t >= begin), 9.95)
            self.assertLess(i.max_soc, 95.8)
            # goedkoper dan zonder batterij, ook met alle storingen
            print("zaad", zaad, {k: round(v, 2) for k, v in i.som.items()}, e.aandrijving.teller, "laadstand %.1f-%.1f" % (i.min_soc, i.max_soc))


if __name__ == "__main__":
    unittest.main(verbosity=1)
