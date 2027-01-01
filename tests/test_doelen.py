"""Toetsen per doelstelling. De doelen staan in DOELSTELLINGEN.md."""
import json
import math
import pathlib
import random
import unittest

from hulp import *


class Doel01Kosten(unittest.TestCase):
    def test_plan_is_goedkoopste_van_alle_rijtjes(self):
        """Klein probleem uitputtend nagerekend: 5 kwartieren, laden of ontladen in stappen."""
        import itertools
        r = random.Random(4)
        i = Instellingen(rustverlies_w=0, uitstel=0, kansen=(0, 1, 0), slijtage=.02)
        for proef in range(6):
            kw = [dict(t=T0 + 900 * n, h=.25, koop=(p := round(r.uniform(.05, .5), 3)), vol=p, verkoop=.05,
                       scen=[(r.uniform(0, 1.2), r.choice([0, 0, r.uniform(0, 1)]))] * 3) for n in range(5)]
            for q in kw:
                q["scen"] = [q["scen"][0]] * 3
            p = Planner(i).plan(T0, 15, [dict(q) for q in kw], 5)        # 0,8 kWh boven de stopgrens van 11%
            eta, best = i.eta, 1e9
            eind = max(0, min(q["koop"] for q in kw) - .02) * eta
            keus = [round(-.6 + .1 * n, 1) for n in range(29)]
            def zoek(n, e, k):
                nonlocal best
                if n == 5:
                    best = min(best, k - eind * min(e, 5 / eta))
                    return
                huis, pv = kw[n]["scen"][0]
                te = huis - pv
                for dc in ([d for d in keus if d <= 2.2] if te >= 0 else [min(-te * eta, 16.8 - e)]):
                    if te >= 0 and dc < 0:
                        dc = -min(-dc, te / eta, e)
                    if e + dc > 16.8:
                        continue
                    ac = te + (dc / eta if dc > 0 else dc * eta)
                    zoek(n + 1, e + dc, k + (ac * kw[n]["koop"] if ac > 0 else ac * .05) + .02 * max(0, dc))
            zoek(0, .8, 0)
            self.assertLessEqual(p["kosten"]["met_netladen"], best + .001)      # numerieke tolerantie van het rooster

    def test_eindwaarde_p17(self):
        p = ems(soc=50).plan
        self.assertAlmostEqual(p["kosten"]["eindprijs"], (.30 - .02) * .92 ** .5, places=3)

    def test_minimumeis_met_batterij_goedkoper(self):
        """De kosten met batterij zijn lager dan zonder batterij."""
        prijs = [.18] * 24 + [.30] * 44 + [.42] * 28
        k = ems(prijzen=prijs, soc=10).plan["kosten"]
        self.assertLess(k["met_netladen"], k["zonder_batterij"])
        self.assertLessEqual(k["met_netladen"], k["zonder_netladen"] + 1e-6)


class Doel02Prijzen(unittest.TestCase):
    def boek(self, vol, zon, t=T27):
        b = Prijzenboek()
        b.ontvang(t, [regel(t, vol, zon, zon, None)])
        return b, b.tarief(int(t))

    def test_afname_en_teruglevering_apart(self):
        for vol, zon in ((.25, .08), (0.0, 0.0), (-.05, -.03)):
            b, x = self.boek(vol, zon)
            self.assertAlmostEqual(x["koop"], vol, 6)
            self.assertAlmostEqual(b.vergoeding(x, 1, 0, 7500), zon, 6)

    def test_ontbrekend_is_onbekend_niet_nul(self):
        b, x = self.boek(.25, .08)
        self.assertIsNone(b.tarief(int(T27 + 900)))
        self.assertEqual(b.ontvang(T27, [dict(regel(T27 + 900, .2), price_tax_included=None)]), [])

    def test_bron_versie_en_foute_regel(self):
        b, x = self.boek(.25, .08)
        self.assertEqual((x["bron"], x["versie"]), ("zonneplan", 1))
        for fout in (dict(regel(T27, .2), end_date=None), dict(regel(T27 + 60, .2)), regel(T27, 99), "tekst"):
            self.assertEqual(b.ontvang(T27, [fout]), [])
        self.assertAlmostEqual(b.volledig(int(T27)), .25)

    def test_grens_7500_kwh_splitst(self):
        b = Prijzenboek()
        b.ontvang(T27, [regel(T27, .25, .11, .10, .09)])
        x = b.tarief(int(T27))
        self.assertAlmostEqual(b.vergoeding(x, 2, 7499, 7500), .11 + .10)
        self.assertAlmostEqual(b.vergoeding(x, 2, 7500, 7500), .20)
        self.assertAlmostEqual(b.vergoeding(x, 2, 0, 7500), .22)


class Doel03Tariefmodel(unittest.TestCase):
    def test_jaargrens(self):
        a, z = op("2026-12-31T23:45:00"), op("2027-01-01T00:00:00")
        b = Prijzenboek()
        b.ontvang(a, [regel(a, .25, .08, .08, .06), regel(z, .25, .08, .08, .06)])
        self.assertAlmostEqual(b.tarief(int(a))["zon"], .25)      # saldering
        self.assertAlmostEqual(b.tarief(int(z))["zon"], .08)
        # handberekening: 1 kWh afname en 1 kWh teruglevering
        self.assertAlmostEqual(.25 - b.vergoeding(b.tarief(int(a)), 1, 0, 7500), 0)
        self.assertAlmostEqual(.25 - b.vergoeding(b.tarief(int(z)), 1, 0, 7500), .17)

    def test_jaaroverschot_2026(self):
        b = Prijzenboek()
        b.ontvang(T0, [regel(T0, .25, .08, .07, .05)])
        x = b.tarief(int(T0), overschot=True)
        self.assertAlmostEqual(x["koop"], .12)
        self.assertAlmostEqual(x["zon"], .08)

    def test_plan_over_de_jaargrens(self):
        t = op("2026-12-31T20:00:00")
        e = ems(t0=t, prijzen=[.30] * 112, zon=[.08] * 112)
        inv = e.plan_invoer(t, 50)
        v = {q["t"]: q["verkoop"] for q in inv["kw"]}
        self.assertAlmostEqual(v[int(op("2026-12-31T23:45:00"))], .30)
        self.assertAlmostEqual(v[int(op("2027-01-01T00:00:00"))], .08)

    def test_betwiste_regel_zichtbaar(self):
        b = Prijzenboek()
        b.ontvang(T27, [regel(T27, .12, .012, .010, -.01)])
        x = b.tarief(int(T27))
        self.assertTrue(x["betwist"])
        self.assertAlmostEqual(x["zon"], -.01)


class Doel04Rangorde(unittest.TestCase):
    def test_noodstop_gaat_voor_alles_en_blijft_na_herstart(self):
        e = ems(prijzen=[-.05] * 96, soc=30, sturen=True)
        e.noodstop(T0 + 5, "proef")
        b = besluit(e, T0 + 10, soc=30, p1=-3000, pv=3500)
        self.assertEqual((b["w"], b["richting"], b["niveau"]), (0, None, 1))
        f = EMS().laad(json.loads(json.dumps(e.bewaar())))
        self.assertEqual(f.regelaar.noodstop["oorzaak"], "proef")

    def test_reset_geweigerd_bij_blokkering(self):
        e = ems(sturen=True)
        e.noodstop(T0, "proef")
        self.assertIn("geweigerd", e.reset(T0, "temperatuur te hoog"))
        self.assertIn("geweigerd", e.reset(T0))           # stop nog niet bevestigd
        for n in range(1, 40):
            e.tik(T0 + n, meting(T0 + n), {LADEN: (False, T0 + n), ONTLADEN: (False, T0 + n)})
        self.assertEqual(e.reset(T0 + 41), "opgeheven")

    def test_goedkoop_laadmoment_met_bms_blokkering(self):
        e = ems(prijzen=[.05] * 4 + [.60] * 92, soc=30)
        self.assertGreater(besluit(e, T0 + 5, soc=30)["w"], 3000)
        b = besluit(e, T0 + 10, soc=30, bms_laad_a=0)
        self.assertEqual(b["w"], 0)
        self.assertIn("BMS", str(b["beperking"]))

    def test_temperatuur(self):
        e = ems(prijzen=[.60] * 96)
        self.assertEqual(besluit(e, T0 + 5, temp=56)["w"], 0)


class Doel05Overschot(unittest.TestCase):
    def test_laadt_ondanks_ongunstige_prijs_en_lager_doel(self):
        e = ems(prijzen=[.60] * 4 + [.10] * 92)
        b = besluit(e, T0 + 5, p1=-3500, pv=4000)
        self.assertEqual(b["richting"], LADEN)
        self.assertAlmostEqual(b["w"], 3500 * .985, delta=15)

    def test_blijft_laden_bij_net_op_nul(self):
        e = ems()
        besluit(e, T0 + 5, p1=-3500, pv=4000)
        b = besluit(e, T0 + 15, p1=0, pv=4000, accu=3447)
        self.assertEqual(b["richting"], LADEN)
        self.assertAlmostEqual(b["w"], 3447, delta=20)

    def test_alle_standen(self):
        for stand in ("automatisch", "uit"):
            e = ems()
            e.regelaar.stand = stand
            self.assertEqual(besluit(e, T0 + 5, p1=-3000, pv=3500)["richting"], LADEN, stand)
        for actie in ("rust", ONTLADEN):
            e = ems()
            e.regelaar.zet_hand(T0, actie, 2000, 600)
            self.assertEqual(besluit(e, T0 + 5, p1=-3000, pv=3500)["richting"], LADEN, actie)

    def test_zonder_plan_en_zonder_prijs(self):
        e = ems(prijzen=[], plan=False)
        self.assertEqual(besluit(e, T0 + 5, p1=-3000, pv=3500)["richting"], LADEN)

    def test_ontladen_is_geen_overschot(self):
        e = ems()
        self.assertNotEqual(besluit(e, T0 + 5, p1=-800, pv=0, accu=-1500)["richting"], LADEN)

    def test_stopt_bij_95(self):
        for soc, richting in ((94, LADEN), (95, None), (96, None)):
            self.assertEqual(besluit(ems(soc=soc), T0 + 5, p1=-3000, pv=3500, soc=soc)["richting"], richting)


class Doel06NetEnZon(unittest.TestCase):
    def test_samen_in_een_opdracht_en_alleen_net_vervalt(self):
        e = ems(prijzen=[.05] * 2 + [.60] * 94, soc=30)
        b = besluit(e, T0 + 5, soc=30, p1=-2000, pv=2500)
        self.assertGreater(b["w"], 6000)
        self.assertAlmostEqual(b["zon_w"], 1970, delta=15)
        self.assertGreater(b["net_w"], 4000)
        e.plan = dict(e.plan, netladen=False)
        b = besluit(e, T0 + 15, soc=30, p1=4500, pv=2500, accu=6400)
        self.assertEqual(b["richting"], LADEN)
        self.assertAlmostEqual(b["w"], 1970, delta=40)

    def test_ruimte_voor_latere_zon(self):
        """Direct laden, wachten of gedeeltelijk laden: zonnige middag verlaagt het netladen."""
        laadt = []
        for piek in (0, 6):
            e = ems(t0=T27, prijzen=[.16] * 24 + [.30] * 44 + [.40] * 28, zon=[.03] * 96, soc=20, plan=False)
            e.zon.reeks = {int(T27) + 1800 * n: [piek * .8 * (20 <= n < 30), piek * (20 <= n < 30), piek * 1.1 * (20 <= n < 30)] for n in range(96)}
            e.zon.ontvangen = T27
            p = e.nieuw_plan(T27 + 1, 20)
            laadt.append(p["net_kwh"] + sum(x["kwh"] for x in p["net_later"]))
        self.assertLess(laadt[1], laadt[0] - 5)

    def test_laaddoel_stopt_alleen_net(self):
        e = ems(prijzen=[.05] * 4 + [.60] * 92, soc=30)
        e.plan = dict(e.plan, doel=40.0)
        self.assertGreater(besluit(e, T0 + 5, soc=39)["w"], 5000)
        self.assertEqual(besluit(e, T0 + 15, soc=40, p1=500 + 9137, accu=9000)["net_w"] or 0, 0)


class Doel07Grootverbruik(unittest.TestCase):
    def test_apparaat_telt_een_keer(self):
        v = Verbruik()
        for d in range(1, 15):
            for u in range(24):
                v.leer(T0 - 86400 * d + 3600 * u, 1.5, airco=1.0, buiten=2, airco_aan=True)
        u = T0 + 3600 * 14
        self.assertAlmostEqual(v.uur(u, .5, 2, True), 1.5, delta=.1)
        self.assertAlmostEqual(v.uur(u, .5, 2, False), .5, delta=.05)

    def test_startkans(self):
        v = Verbruik()
        v.met_airco = False
        for d in range(1, 15):
            v.leer(T0 - 86400 * d + 3600 * 20, .5 + (d % 2), toestellen={"vaatwasser": float(d % 2)})
        self.assertAlmostEqual(v.uur(T0 + 3600 * 20, .5), 1.0, delta=.05)     # kans 50% maal 1 kWh
        self.assertAlmostEqual(v.uur(T0 + 3600 * 20, .8), 1.5, delta=.05)

    def test_inductiepiek_verlaagt_netladen_op_die_fase(self):
        e = ems(prijzen=[.05] * 8 + [.60] * 88, soc=30)
        a = besluit(e, T0 + 5, soc=30, p1=600)["w"]
        b = besluit(e, T0 + 15, soc=30, p1=600 + 3700 + a / .985, accu=a, fase=[200 + 3700 + a / 2.955, 200 + a / 2.955, 200 + a / 2.955])
        self.assertEqual(b["w"], 0)                        # huis en batterij samen 29,9 A: eerst 0 W
        b = besluit(e, T0 + 45, soc=30, p1=600 + 3700, fase=[3900, 200, 200])
        self.assertLess((3900 + b["w"] / 2.955) / 232, 23.76)
        self.assertGreater(b["w"], 3000)                   # daarna weer laden, met wat de fase toelaat

    def test_actuele_last_werkt_door_in_het_plan(self):
        e = ems()
        e.huis_nu = 4000
        a = e.plan_invoer(T0, 50)["kw"]
        e.huis_nu = 300
        b = e.plan_invoer(T0, 50)["kw"]
        self.assertGreater(a[0]["scen"][1][0], b[0]["scen"][1][0])
        self.assertAlmostEqual(a[5]["scen"][1][0], b[5]["scen"][1][0])


class Doel08GeenExport(unittest.TestCase):
    def test_volgt_tekort_en_stopt_bij_overschot(self):
        e = ems(prijzen=[.60] * 96)
        self.assertLessEqual(besluit(e, T0 + 5, p1=1500)["w"], 1500 / .981)
        self.assertNotEqual(besluit(ems(), T0 + 5, p1=-1700, pv=2000)["richting"], ONTLADEN)

    def test_wegvallend_verbruik_in_een_stap(self):
        e = ems(prijzen=[.60] * 96)
        besluit(e, T0 + 5, p1=0, accu=-2548)
        b = besluit(e, T0 + 15, p1=-2000, accu=-2548)
        self.assertLessEqual(b["w"], 520)

    def test_hand_en_hoge_vergoeding_geven_geen_uitzondering(self):
        e = ems(t0=T27, prijzen=[.30] * 96, zon=[.90] * 96)
        q = e.plan_invoer(T27, 50)["kw"]
        e.regelaar.zet_hand(T27, ONTLADEN, 9000, 600)
        b = besluit(e, T27 + 5, p1=700)
        self.assertLessEqual(b["w"], 700 / .981)
        for x in e.plan["verloop"]:
            self.assertLessEqual(x[3], 9000)
        for x, y in zip(e.plan["verloop"], q):
            self.assertLessEqual(x[3] / 1000 * y["h"] * .92 ** .5, max(0, y["scen"][1][0] - y["scen"][1][1]) + .04 * y["h"] + .01)

    def test_ongeldige_meting_blokkeert(self):
        e = ems(prijzen=[.60] * 96)
        self.assertEqual(besluit(e, T0 + 100, p1=(1500, T0 + 30))["w"], 0)
        self.assertEqual(besluit(e, T0 + 100, accu=(None, T0 + 100))["w"], 0)


class Doel09Dekking(unittest.TestCase):
    def test_tekort_met_oorzaak_en_periode(self):
        e = ems(prijzen=[.30] * 96, soc=15)
        t = e.plan["tekort"]
        self.assertEqual(t["oorzaak"], "laden loont niet")
        self.assertGreater(t["tekort_kwh"], 5)
        self.assertIsNotNone(t["van"])
        b = []
        for n in range(1, 400, 5):
            b += e.tik(T0 + n, meting(T0 + n, soc=15), {LADEN: (False, T0 + n), ONTLADEN: (False, T0 + n)})[1]
        self.assertTrue(any(x["code"] == "economische_keuze" for x in b))
        self.assertEqual(sum(x["code"] == "economische_keuze" for x in b), 1)

    def test_reserve_voor_dure_uren(self):
        e = ems(prijzen=[.20] * 40 + [.60] * 40 + [.20] * 16, soc=40, slijtage=.5)
        self.assertGreater(e.plan["reserve"], 35)
        b = besluit(e, T0 + 5, soc=min(40, int(e.plan["reserve"])))
        self.assertIsNone(b["richting"])
        self.assertIn("reserve", b["reden"])


class Doel10Prijsblokkering(unittest.TestCase):
    def test_grenswaarden(self):
        for p, mag in ((-.01, False), (0.0, True), (.01, True)):
            for t in (T0, T27):
                e = ems(t0=t, prijzen=[p] + [p] * 95, zon=[-.05] * 96, plan=False)
                b = besluit(e, t + 5, p1=1500)
                self.assertEqual(b["richting"] == ONTLADEN, mag, (p, t))

    def test_onbekend_en_eerder_negatief(self):
        e = ems(prijzen=[], plan=False)
        b = besluit(e, T0 + 5, p1=1500)
        self.assertEqual((b["richting"], b["reden"]), (ONTLADEN, "prijs onbekend: huisondersteuning als terugval"))
        e = ems(prijzen=[-.05, .3], plan=False)
        e.neem_prijzen(T0 + 10, [])                      # bron valt weg
        e = EMS().laad(json.loads(json.dumps(e.bewaar())))  # herstart
        self.assertEqual(besluit(e, T0 + 20, p1=1500)["w"], 0)
        self.assertEqual(besluit(e, T0 + 905, p1=1500)["richting"], ONTLADEN)

    def test_correctie_heft_op_en_vooruit_stoppen(self):
        e = ems(prijzen=[-.05, .3], plan=False)
        e.neem_prijzen(T0 + 10, [regel(T0, .02)])
        self.assertEqual(besluit(e, T0 + 20, p1=1500)["richting"], ONTLADEN)
        e = ems(prijzen=[.3, -.05], plan=False)
        self.assertEqual(besluit(e, T0 + 800, p1=1500)["richting"], ONTLADEN)
        self.assertEqual(besluit(e, T0 + 890, p1=1500)["w"], 0)

    def test_handbediening_verruimt_niet(self):
        e = ems(prijzen=[-.05] * 96, plan=False)
        e.regelaar.zet_hand(T0, ONTLADEN, 2000, 600)
        self.assertNotEqual(besluit(e, T0 + 5, p1=1500)["richting"], ONTLADEN)

    def test_schatting_is_geen_bekende_prijs(self):
        e = ems(prijzen=[], plan=False)
        zet_prijzen(e, T0, [-.05] * 4, bron="schatting")
        self.assertEqual(besluit(e, T0 + 5, p1=1500)["richting"], ONTLADEN)


class Doel11Vermogen(unittest.TestCase):
    def test_nooit_boven_9000_en_binnen_fase(self):
        r = random.Random(2)
        for _ in range(3000):
            e = ems_kort(r)
            f = [r.uniform(-5000, 5200) for _ in range(3)]
            b = besluit(e, T0 + 5, soc=50, p1=round(sum(f)), fase=f, pv=max(0, -sum(f)))
            self.assertLessEqual(b["w"], 9000)
            if b["richting"]:
                s = 1 if b["richting"] == LADEN else -1
                ac = s * (b["w"] / .985 if s > 0 else b["w"] * .981)
                for x in f:
                    voor, na = abs(x) / 232, abs(x + ac / 3) / 232
                    self.assertTrue(na <= 23.77 or na <= voor + 1e-6 or b["w"] == 10 and na <= 25, (f, b["w"], b["richting"]))

    def test_fase_bij_ontladen(self):
        e = ems(prijzen=[.6] * 96)
        f = [-5200, 4000, 4000]              # fase 1 levert al terug, fasen 2 en 3 vragen
        b = besluit(e, T0 + 5, p1=2800, fase=f)
        self.assertLess(b["max_ontladen_w"], 1000)

    def test_bms_grens_beide_richtingen(self):
        e = ems(prijzen=[.6] * 96)
        self.assertLessEqual(besluit(e, T0 + 5, p1=6000, bms_ontlaad_a=5)["w"], 5 * 410)
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        self.assertLessEqual(besluit(e, T0 + 5, soc=30, bms_laad_a=10)["w"], 10 * 410)

    def test_zonder_fasemeting(self):
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        self.assertEqual(besluit(e, T0 + 5, soc=30, fase2=(None, T0))["w"], 0)            # geen netladen
        self.assertEqual(besluit(e, T0 + 6, soc=8, fase2=(None, T0))["w"], 0)             # ook geen bijladen
        b = besluit(e, T0 + 15, soc=30, p1=-5000, pv=5500, fase2=(None, T0))
        self.assertEqual((b["w"], b["grens_laden"]), (0, "geen geldige fasemeting"))       # ook geen zonneladen
        e = ems(prijzen=[.6] * 96)
        self.assertEqual(besluit(e, T0 + 5, p1=2500)["richting"], ONTLADEN)
        b = besluit(e, T0 + 15, p1=2500, fase1=(None, T0))
        self.assertEqual((b["w"], b["niveau"]), (0, 2))                                    # en geen ontladen

    def test_overschrijding_zonder_fasemeting(self):
        """Zonder fasemeting gaf 3.000 W in beide richtingen een overschrijding: 22,8 A werd 27,2 A."""
        v = 230
        for teken, p1, pv in ((1, -3000, 9000), (-1, 2200, 0)):
            f = [teken * 22.8 * v, 0, 0]
            f[1] = p1 - f[0]
            e = ems(prijzen=[.6] * 96)
            for blind in (True, False):
                k = dict(fase1=(None, T0)) if blind else {}
                b = besluit(e, T0 + (5 if blind else 15), p1=p1, pv=pv, fase=f, **{f"spanning{n}": v for n in (1, 2, 3)}, **k)
                s = 0 if not b["richting"] else 1 if b["richting"] == LADEN else -1
                ac = b["w"] / .985 if s > 0 else -b["w"] * .981
                self.assertLessEqual(abs(f[0] + ac / 3) / v, 23.8)
                if blind:
                    self.assertEqual(b["w"], 0)

    def test_som_van_fasen_past_niet(self):
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        b = besluit(e, T0 + 5, soc=30, p1=500, fase=[-1500, 1200, 3500])
        self.assertIn("fasemeting", b["fout"])


def ems_kort(r):
    e = ems(plan=False)
    k = kwartier(T0)
    e.plan = dict(ok=True, t=T0 + 1, q0=k, reserve=10, doel=95.0, netladen=r.random() < .5, reserves=[], volgend=None,
                  net_kwh=2, kosten={}, tekort={})
    return e



class Doel11Grenzen(unittest.TestCase):
    """Fasegrenzen, temperatuur en onmogelijke waarden."""

    def _laden(self, t=5, **k):
        return besluit(ems(prijzen=[.05] * 8 + [.6] * 88, soc=30), T0 + t, soc=30, **k)

    def test_gemeten_stroom_telt(self):
        """4.700 W op fase 1 bij 232 V. De grens volgt uit de gemeten stroom plus 1 A (afkappen)."""
        for a, grens in ((18, 2430), (20, 1914), (21, 1218), (22, 522), (23, 0), (24, 0), (25, 0), (26, 0), (40, 0)):
            b = self._laden(p1=4700, fase=[4700, 0, 0], stroom1=a)
            self.assertLessEqual(b["max_laden_w"], grens + 1, a)
            if a >= 20:                                    # 18 A bij 20,3 A aan vermogen kan niet; dan telt een extra marge
                self.assertGreaterEqual(b["max_laden_w"], .98 * grens - 1, a)
            self.assertEqual(b["w"] > 0, a < 23, a)

    def test_zonder_stroommeting_staat_de_batterij_stil(self):
        for n in (1, 2, 3):
            for x in ((None, T0 + 5), (3, T0 - 40)):
                b = self._laden(p1=900, **{f"stroom{n}": x})
                self.assertEqual((b["w"], "fasemeting" in b["fout"]), (0, True))
                b = besluit(ems(prijzen=[.6] * 96), T0 + 5, p1=1500, **{f"stroom{n}": x})
                self.assertEqual((b["w"], b["richting"]), (0, None))

    def test_25_ampere_geeft_0_watt_in_de_belastende_richting(self):
        for f, a in ((5600, 25), (5600, 31), (5900, 25), (1000, 25)):
            b = self._laden(p1=f, fase=[f, 0, 0], stroom1=a)
            self.assertEqual((b["w"], b["max_laden_w"]), (0, 0), (f, a))
        b = self._laden(p1=5600, fase=[5600, 0, 0], stroom1=24)
        self.assertEqual((b["w"], b["max_laden_w"]), (0, 0))             # 23,75 tot 25 A: niet beginnen met laden
        for a, w in ((24, 10), (25, 0)):
            e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
            e.regelaar.modus, e.regelaar.soort, e.regelaar.w = LADEN, "net", 3000
            b = besluit(e, T0 + 5, soc=30, p1=5600, fase=[5600, 0, 0], stroom1=a)
            self.assertEqual((b["w"], b["max_laden_w"]), (w, 0))         # loopt het laden al, dan blijft de schakelaar aan op 10 W
        e = ems(prijzen=[.6] * 96)
        b = besluit(e, T0 + 5, p1=5900, fase=[5900, 0, 0], stroom1=25)
        self.assertEqual(b["richting"], ONTLADEN)                        # ontladen ontlast een fase die afneemt
        b = besluit(ems(prijzen=[.6] * 96), T0 + 5, p1=1000, fase=[-5900, 3450, 3450], stroom1=25)
        self.assertEqual((b["w"], b["max_ontladen_w"]), (0, 0))          # en belast een fase die levert

    def test_25_ampere_werkt_25_seconden_door(self):
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        r = e.regelaar
        for t, a, f, nul in ((5, 26, 5900, True), (15, 5, 1000, True), (25, 5, 1000, True), (35, 5, 1000, False)):
            r.p1_t = None
            e.denkbeeldig = False
            e.tik(T0 + t, meting(T0 + t, soc=30, p1=f, fase=[f, 0, 0], stroom1=a), {LADEN: (False, T0 + t), ONTLADEN: (False, T0 + t)})
            self.assertEqual(e.besluit["w"] == 0, nul, t)

    def test_blindstroom_blijft_binnen_de_werkgrens(self):
        r = random.Random(11)
        for _ in range(3000):
            f = [r.uniform(-4500, 5200) for _ in range(3)]
            q = [r.choice((0, r.uniform(0, 15))) for _ in range(3)]
            amp = [math.hypot(x / 232, y) for x, y in zip(f, q)]
            b = besluit(ems_kort(r), T0 + 5, soc=50, p1=round(sum(f)), fase=f, pv=max(0, -sum(f)),
                        **{f"stroom{n + 1}": int(amp[n]) for n in range(3)})
            if not b["richting"]:
                continue
            ac = b["w"] / .985 if b["richting"] == LADEN else -b["w"] * .981
            for x, y, voor in zip(f, q, amp):
                na = math.hypot((x + ac / 3) / 232, y)
                self.assertTrue(na <= 23.77 or na <= voor + 1e-6 or b["w"] == 10 and na < 25.02, (f, q, b["w"], b["richting"]))

    def test_fasen_komen_na_de_netmeting(self):
        """De fasewaarden kunnen iets later komen dan de netmeting. Zij tellen met hun eigen tijdstip, en elke nieuwe waarde
        telt direct."""
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        e.denkbeeldig = False
        s = lambda t: {LADEN: (False, t), ONTLADEN: (False, t)}
        oud = {k: (v[0], T0 + .5) for k, v in meting(T0, soc=30, p1=900).items() if k[:-1] in ("fase", "stroom", "spanning")}
        e.tik(T0 + 1, dict(meting(T0, soc=30, p1=900), **oud), s(T0 + 1))
        self.assertGreater(e.besluit["w"], 8000)
        nieuw = meting(T0 + 10, soc=30, p1=5900, fase=[5700, 100, 100])
        e.tik(T0 + 10.1, dict(nieuw, **oud), s(T0 + 10.1))               # netmeting binnen, fasen nog niet
        half = dict(nieuw, **oud)
        half["fase1"] = (5700, T0 + 10.5)
        self.assertGreater(e.besluit["w"], 8000)
        e.tik(T0 + 10.5, half, s(T0 + 10.5))                             # half telegram: fase 1 staat op 24,6 A
        self.assertEqual((e.regelaar.fase_hist[-1]["t"], e.besluit["max_laden_w"]), (T0 + 10.5, 0))
        vol = {k: (nieuw[k][0], T0 + 10.6) for k in oud}
        e.tik(T0 + 10.7, dict(nieuw, **vol), s(T0 + 10.7))
        self.assertEqual(e.regelaar.fase_hist[-1]["t"], T0 + 10.6)
        self.assertEqual(e.besluit["max_laden_w"], 0)

    def test_half_telegram_geeft_geen_storing(self):
        """Een regelstap tussen twee fasewaarden door mag de som van de fasen niet afkeuren."""
        e = ems(prijzen=[.6] * 96, soc=50)
        besluit(e, T0 + 5, p1=900)
        m = meting(T0 + 15, p1=6000, fase=[4000, 1000, 1000])
        for k in ("fase2", "fase3", "stroom2", "stroom3", "spanning2", "spanning3"):
            m[k] = (meting(T0, p1=900)[k][0], T0 + 5)
        e.tik(T0 + 15, m, {LADEN: (False, T0 + 15), ONTLADEN: (False, T0 + 15)})
        self.assertNotIn("fasemeting", e.besluit["fout"])
        m.update({k: v for k, v in meting(T0 + 15, p1=6000, fase=[1000, 1000, 1000]).items() if k[:4] == "fase"})
        e.tik(T0 + 16, m, {LADEN: (False, T0 + 16), ONTLADEN: (False, T0 + 16)})
        self.assertIn("fasemeting", e.besluit["fout"])

    def test_fasebelasting_telt_ook_rond_een_herstart(self):
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        i = Installatie(int(T0), lambda t: 500 + (5000 if t > T0 + 245 else 0), lambda t: 0, soc=30, fase=(1, 0, 0))
        e.sturen = True
        sp = []
        draai(i, e, 300, spoor=sp)
        self.assertTrue(any(x[3]["w"] == 0 for x in sp if T0 + 245 < x[0] < T0 + 262))

    def test_temperatuurafbouw(self):
        """Afbouw voor elke halve graad."""
        for n in range(-60, 201):
            t = n / 2
            hoog = max(min((55 - t) / 5, 1), 0)
            c = 0 if t <= 0 else min(.25 + t * .075, 1) * hoog
            d = 0 if t <= -10 else min(.25 + (t + 10) * .075, 1) * hoog
            b = self._laden(p1=300, temp=t)
            self.assertAlmostEqual(b["max_laden_w"], 9000 * c, delta=1, msg=t)
            self.assertLessEqual(b["w"], 9000 * c + .1)
            b = besluit(ems(prijzen=[.6] * 96), T0 + 5, p1=12000, fase=[4000] * 3, temp=t)
            self.assertAlmostEqual(b["max_ontladen_w"], 9000 * d, delta=1, msg=t)
            self.assertLessEqual(b["w"], 9000 * d + .1)

    def test_onmogelijke_waarden_stoppen(self):
        for k, bron in ((dict(p1=26000), "netmeting"), (dict(accu=12500), "omvormer"), (dict(temp=-40), "temperatuur"),
                        (dict(temp=130), "temperatuur"), (dict(stroom2=140), "fasemeting")):
            b = self._laden(**{"p1": 300, "fase": [100] * 3, **k})
            self.assertEqual((b["w"], bron in b["fout"]), (0, True), k)
        self.assertIn("opwekmeting", self._laden(p1=300, pv=-5)["fout"])
        # huisverbruik (netmeting min batterij plus opwek) boven 25.000 W: stoppen
        for pv, w in ((4000, True), (6000, False)):
            b = besluit(ems(prijzen=[.6] * 96), T0 + 5, p1=20000, fase=[6600] * 3, pv=pv)
            self.assertEqual("energiebalans" not in b["reden"], w, pv)

    def test_grenzen_kunnen_niet_ruimer(self):
        for k in (dict(temp_hoog=60), dict(temp_nul_laden=-5), dict(temp_nul_ontladen=-20), dict(temp_begin=.5),
                  dict(temp_per_graad=.2), dict(fase_stap=0), dict(fase_kijk_s=5), dict(fase_blind=8)):
            with self.assertRaises(ValueError):
                Instellingen(**k)
        Instellingen(temp_hoog=50, temp_nul_laden=5, fase_stap=2)


class OngelijktijdigeFasewaarden(unittest.TestCase):
    """Een oudere waarde van een andere fase mag een actuele overschrijding van 26 A op fase 1 niet verbergen."""
    WAARDEN = [f"{s}{n}" for s in ("fase", "stroom", "spanning") for n in (1, 2, 3)]

    def _proef(self, laden, dt, veld):
        e = ems(prijzen=[.05] * 8 + [.6] * 88 if laden else [.6] * 96, soc=50)
        e.denkbeeldig = False
        s = lambda t: {LADEN: (False, t), ONTLADEN: (False, t)}
        for t in (0, 5, 10):
            e.tik(T0 + t, meting(T0 + t, p1=900), s(T0 + t))
        f = [6000, 100, 100] if laden else [-6000, 3150, 3100]
        m = meting(T0 + 20, p1=sum(f), fase=f, stroom1=26)
        if dt:
            oud = meting(T0 + 20 - dt, p1=900)[veld] if veld[-1] == "1" and veld != "spanning1" else (m[veld][0], T0 + 20 - dt)
            m[veld] = oud                       # bij fase 1 zelf: de oude, lage waarde; de andere waarde van fase 1 is nieuw
        e.tik(T0 + 20, m, s(T0 + 20))
        return e.besluit

    def test_actuele_overschrijding_gaat_voor_op_oudere_meting(self):
        for laden in (True, False):
            for veld in self.WAARDEN:
                for dt in (0, .5, 2, 2.1, 5, 10, 19.9):
                    b = self._proef(laden, dt, veld)
                    r = LADEN if laden else ONTLADEN
                    self.assertFalse(b["richting"] == r and b["w"], (r, veld, dt, b["w"], b["reden"]))
                    self.assertEqual(b["max_laden_w" if laden else "max_ontladen_w"], 0, (r, veld, dt))

    def test_tegenstrijdige_waarden_uit_een_telegram(self):
        """Vermogen en stroom die niet bij elkaar kunnen horen: de richting is onbekend, dus geen richting op 25 A of meer."""
        for f, a in ((-2000, 26), (2000, 26), (-6000, 12), (6000, 12)):
            for prijzen, r in (([.05] * 8 + [.6] * 88, LADEN), ([.6] * 96, ONTLADEN)):
                b = besluit(ems(prijzen=prijzen, soc=50), T0 + 5, p1=f + 3000, fase=[f, 1500, 1500], stroom1=a)
                if a >= 25:
                    self.assertEqual((b["w"], b["max_laden_w"], b["max_ontladen_w"]), (0, 0, 0), (f, a))
                else:
                    self.assertEqual(b["max_laden_w" if f > 0 else "max_ontladen_w"], 0, (f, a))
        # minder stroom (15 A) dan het vermogen vraagt (20 A teruglevering) kan niet: laden rekent dan met 15 A afname
        b = besluit(ems(prijzen=[.05] * 8 + [.6] * 88, soc=50), T0 + 5, p1=-1640, fase=[-4640, 1500, 1500], stroom1=15, pv=9000)
        self.assertLess(b["max_laden_w"], 6000)
        # gewone blindstroom verandert niets: 26 A bij 5.500 W afname blokkeert laden, niet ontladen
        b = besluit(ems(prijzen=[.6] * 96), T0 + 5, p1=5900, fase=[5500, 200, 200], stroom1=26)
        self.assertEqual((b["richting"], b["max_laden_w"]), (ONTLADEN, 0))
        # ook geen 10 W aanhouden als het laden al loopt
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=50)
        e.regelaar.modus, e.regelaar.soort, e.regelaar.w = LADEN, "net", 3000
        self.assertEqual(besluit(e, T0 + 5, p1=1000, fase=[-2000, 1500, 1500], stroom1=25)["w"], 0)

    def test_blindstroom_bij_lopend_laden(self):
        """Laden met 9.000 W loopt. Wat er na de meting nog mag, blijft met blindstroom erbij binnen 23,75 A."""
        class Vol:
            richting, w = LADEN, 9000
            verwacht, onrust = lambda self, t, m: (9000, False), lambda self, t: False
        for p in range(0, 5750, 50):
            for q in range(0, 24):
                g = Regelaar(Instellingen(), Prijzenboek())
                m = meting(T0, fase=[p, 0, 0], p1=p, stroom1=int(math.hypot(p / 230, q)), spanning1=230, stroom2=0, stroom3=0)
                g._fasen(m, Vol())
                ml = g.grenzen(T0, m, {})[0][1]
                if ml > 0:
                    self.assertLessEqual(math.hypot((p - 9000 / .985 / 3 + ml / .985 / 3) / 230, q), 23.76, (p, q))

    def test_waarde_die_blijft_hangen(self):
        """Fase 1 loopt op naar 26 A terwijl één waarde niet meer vernieuwt: nooit laden, en na 30 s een storing."""
        for veld in self.WAARDEN:
            e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
            e.denkbeeldig = False
            for t in range(0, 76, 5):
                q = t // 10 * 10
                m = meting(T0 + q, soc=30, **(dict(p1=6200, fase=[6000, 100, 100], stroom1=26) if q >= 20 else dict(p1=900)))
                if q >= 20:
                    m[veld] = (meting(T0, soc=30, p1=900)[veld][0], T0 + 10)
                e.tik(T0 + t, m, {LADEN: (False, T0 + t), ONTLADEN: (False, T0 + t)})
                self.assertEqual(e.besluit["w"] == 0, t >= 20, (veld, t))
            self.assertIn("fasemeting", e.besluit["fout"])

    def test_werkelijke_stroom_blijft_binnen_de_werkgrens(self):
        """Los van de eigen formules nagerekend: 600 reeksen met wisselend huis, wisselende batterij en waarden die elk op hun
        eigen moment binnenkomen. Wat het EMS toestaat, mag geen fase boven 23,75 A brengen, gerekend met de laatst zichtbare last."""
        class Batterij:
            """Batterij waarvan het verloop precies bekend is, zodat alleen de fasebewaking wordt getoetst."""
            richting, w, terug, sinds = None, 0, False, None

            def __init__(self, r):
                self.stap = sorted([(0, 0)] + [(r.uniform(5, 60), r.choice((0, 9000, 5000, -3000, -9000))) for _ in range(3)])

            def dc(self, t):
                return [w for a, w in self.stap if a <= t][-1]

            def verwacht(self, t, _):
                return self.dc(t - T0), False

            def onrust(self, _):
                return False
        r, i, gestuurd = random.Random(3), Instellingen(), 0
        for reeks in range(600):
            g, a = Regelaar(i, Prijzenboek()), Batterij(r)
            huis = [sorted([(0, r.uniform(-2500, 2500))] + [(r.uniform(5, 60), r.uniform(-5000, 5200)) for _ in range(2)]) for _ in range(3)]
            last = lambda n, t: [w for x, w in huis[n] if x <= t][-1]
            gelijk = reeks % 4 == 0                               # alles uit hetzelfde telegram: dan ook met veel blindstroom
            blind = [r.choice((0, 0, r.uniform(0, 15 if gelijk else 5))) for _ in range(3)]
            laat = {v: 0 if gelijk else r.choice((0, 0, r.uniform(0, 9.9), r.uniform(0, 25))) for v in self.WAARDEN}
            ac = lambda t: g.ac(a.dc(t)) / 3
            for t in range(30, 70, 5):
                m, gezien = dict(soc=(50, 0), bms_v=(400, 0), bms_laad_a=(50, 0), bms_ontlaad_a=(50, 0), temp=(20, 0)), {}
                for v in self.WAARDEN:
                    q = int((t - laat[v]) // 10 * 10)                     # laatste telegram dat van deze waarde zichtbaar is
                    n = int(v[-1]) - 1
                    w = last(n, q) + ac(q)
                    m[v] = ({"f": round(w), "s": 230}[v[0]] if v[:2] != "st" else int(math.hypot(w / 230, blind[n])), T0 + q)
                    gezien[v] = q
                g._fasen(m, a)
                (_, ml), (_, mo), _, _ = g.grenzen(T0 + t, m, {})
                for n in range(3):
                    q = max(gezien[f"fase{n + 1}"], gezien[f"stroom{n + 1}"])
                    if ml > 0:
                        self.assertLessEqual(math.hypot((last(n, q) + ml / .985 / 3) / 230, blind[n]), 23.76, (reeks, t, n, blind))
                    if mo > 0:
                        self.assertLessEqual(math.hypot((last(n, q) - mo * .981 / 3) / 230, blind[n]), 23.76, (reeks, t, n, blind))
                gestuurd += ml > 0 or mo > 0
        self.assertGreater(gestuurd, 3000)


class Doel12Laadstand(unittest.TestCase):
    def test_ondergrens(self):
        for soc, mag in ((9, False), (10, False), (11, False), (12, True), (15, True)):
            e = ems(prijzen=[.60] * 96, soc=soc)
            self.assertEqual(besluit(e, T0 + 5, soc=soc, p1=1500)["richting"] == ONTLADEN, mag, soc)
            e.regelaar.zet_hand(T0, ONTLADEN, 2000, 600)
            self.assertEqual(besluit(e, T0 + 6, soc=soc, p1=1500)["richting"] == ONTLADEN, mag, soc)

    def test_herstel_en_melding(self):
        e = ems(prijzen=[.60] * 96, soc=8)
        b = besluit(e, T0 + 5, soc=8, p1=1500)
        self.assertEqual((b["richting"], b["niveau"]), (LADEN, 2))
        self.assertIn("laadstand", e.bewaking.actief)
        self.assertEqual(besluit(e, T0 + 100, soc=11, p1=3500, accu=2000)["richting"], LADEN)      # minstens 180 s
        b = besluit(e, T0 + 190, soc=11, p1=3500, accu=2000)
        self.assertNotEqual(b["richting"], LADEN)
        self.assertNotIn("laadstand", e.bewaking.actief)
        e = ems(prijzen=[.60] * 96, soc=8, herstel_laden=False)
        self.assertIsNone(besluit(e, T0 + 5, soc=8, p1=1500)["richting"])

    def test_bijladen_start_op_de_grens(self):
        """Bij een gemelde 10% zakt de batterij in rust verder; wachten op 9% zou al een overschrijding zijn."""
        for stand in ("automatisch", "uit"):
            e = ems(prijzen=[.60] * 96, soc=10)
            e.regelaar.stand = stand
            b = besluit(e, T0 + 5, soc=10, p1=400)
            self.assertEqual((b["richting"], b["w"], b["niveau"]), (LADEN, 2000, 2))
        e = ems(prijzen=[.60] * 96, soc=10, herstel_laden=False)
        self.assertIsNone(besluit(e, T0 + 5, soc=10, p1=400)["richting"])
        self.assertIsNone(besluit(ems(prijzen=[.60] * 96, soc=11), T0 + 5, soc=11, p1=400)["richting"])

    def test_zelfde_bodem_in_plan_regeling_en_voorraad(self):
        i = Instellingen()
        self.assertEqual((i.bodem, round(i.ruimte_kwh, 6)), (11, 16.8))
        e = ems(prijzen=[.60] * 96, soc=11)
        self.assertGreaterEqual(min(r for _, r in e.plan["reserves"]), 11)
        e.voorraad(T0 + 60, 11)
        self.assertEqual(list(e.boek.voorraad.values())[0]["eind"][1], 0)
        for k in (dict(soc_stap=.5), dict(herstel_tot=10.5)):
            with self.assertRaises(ValueError):
                Instellingen(**k)

    def test_grenzen_alleen_strenger(self):
        for k in (dict(soc_min=5), dict(soc_max=100), dict(max_w=10000), dict(fase_a=32), dict(herstart_s=300)):
            with self.assertRaises(ValueError):
                Instellingen(**k)

    def test_plan_ook_buiten_het_venster(self):
        for soc in (4, 9, 96, 100):
            self.assertTrue(ems(soc=soc).plan["ok"])

    def test_geen_laadstand(self):
        self.assertEqual(besluit(ems(), T0 + 5, soc=(None, T0))["w"], 0)


class Doel13Horizon(unittest.TestCase):
    def test_nieuwe_en_gewijzigde_prijs_geeft_herplanning(self):
        e = ems(prijzen=[.30] * 60)
        self.assertEqual(e.plan["kwartieren"], 60)
        e.neem_prijzen(T0 + 5, [regel(T0 + 900 * n, .10) for n in range(60, 96)])
        self.assertIn("nieuwe", e.wil_plan(T0 + 6))
        e.nieuw_plan(T0 + 6, 50)
        self.assertEqual(e.plan["kwartieren"], 96)
        e.neem_prijzen(T0 + 7, [regel(T0 + 900 * n, .10) for n in range(60, 96)])
        self.assertIsNone(e.wil_plan(T0 + 8))                       # zelfde prijzen: geen herplanning
        e.neem_prijzen(T0 + 9, [regel(T0 + 900 * 70, .02)])
        self.assertIsNotNone(e.wil_plan(T0 + 10))

    def test_gat_blijft_zichtbaar_en_telt_later_mee(self):
        p = [.30] * 80
        e = ems(prijzen=p, plan=False)
        for n in range(30, 34):
            del e.prijzen.rij[kwartier(T0) + 900 * n]
        q = e.nieuw_plan(T0 + 1, 50)
        self.assertEqual((q["kwartieren"], len(q["gaten"])), (80, 4))

    def test_zomertijd(self):
        for d, n in (("2027-03-28", 92), ("2027-10-31", 100)):
            t = op(d + "T00:00:00")
            self.assertEqual((dagbegin(t + 40000, 1) - dagbegin(t + 40000)) // 900, n)

    def test_plannen_rond_de_klokwissel(self):
        """Elk uur van de dagen rond zomer- en wintertijd levert een plan zonder gaten."""
        for d in ("2027-03-27", "2027-10-30"):
            t0 = op(d + "T00:00:00")
            e = ems(t0=t0, prijzen=[.30] * 300, plan=False)
            for u in range(0, 49):
                inv = e.plan_invoer(t0 + 3600 * u, 50)
                self.assertEqual(inv["gaten"], [])
                self.assertEqual(inv["kw"][-1]["t"] + 900, dagbegin(t0 + 3600 * u, 2) if 300 * 900 + t0 >= dagbegin(t0 + 3600 * u, 2) else t0 + 270000)

    def test_laatste_kwartier_van_de_bekende_prijzen(self):
        """Een plan met één kwartier heeft geen volgend kwartier; de regeling moet dan gewoon doorgaan."""
        e = ems(prijzen=[.40], soc=50)
        self.assertIsNone(e.plan["volgend"])
        e.plan["t"] = T0 + 890
        b = besluit(e, T0 + 905, p1=1500)                      # nieuw kwartier zonder prijs, plan nog van het vorige
        self.assertEqual(b["richting"], ONTLADEN)

    def test_schatting_wordt_vervangen(self):
        e = ems(prijzen=[.30] * 8, plan=False)
        e.neem_markt(T0, {int(T0) + 900 * n: .15 for n in range(12)})
        r = e.prijzen.rij[int(T0) + 900 * 10]
        self.assertEqual(r["bron"], "schatting")
        self.assertAlmostEqual(r["vol"], .30, places=6)
        e.neem_prijzen(T0, [regel(T0 + 9000, .22)])
        self.assertEqual(e.prijzen.rij[int(T0) + 9000]["bron"], "zonneplan")


class Doel14Zon(unittest.TestCase):
    def leer(self, deel, dagen=40):
        z = Zon(Instellingen())
        f = []
        for d in range(dagen):
            t = op("2027-03-01T05:00:00") + 86400 * d
            z.reeks, z.ontvangen = {}, None
            z.ontvang(t, [dict(period_start=datetime.fromtimestamp(dagbegin(t) + 1800 * n, NL), pv_estimate=2.0 if 16 <= n < 36 else 0,
                               pv_estimate10=1.0 if 16 <= n < 36 else 0, pv_estimate90=2.4 if 16 <= n < 36 else 0) for n in range(48)], t)
            z.leer_dag(lokaal(t).strftime("%Y-%m-%d"), 20 * (deel(d) if callable(deel) else deel), 1.0)
            f.append(z.factor)
        return z, f

    def test_leert_geleidelijk_en_begrensd(self):
        z, f = self.leer(.6)
        self.assertEqual(f[12], 1.0)                                   # eerst 14 geldige dagen
        self.assertLessEqual(max(abs(a - b) for a, b in zip(f, f[1:])), .0501)
        self.assertAlmostEqual(z.factor, .6, delta=.03)
        self.assertGreaterEqual(self.leer(.1)[0].factor, .5)

    def test_verslechtering_wordt_teruggenomen(self):
        z, f = self.leer(lambda d: .6 if d < 25 else 1.05, 50)
        self.assertGreater(z.factor, .9)

    def test_uitval_telt_niet_en_terugval(self):
        z, _ = self.leer(0.0)
        self.assertEqual((z.factor, len(z.paren)), (1.0, 0))
        z.uur = {"12": [1.0, 2.0, 3.0]}
        t = op("2027-06-01T12:00:00")
        self.assertFalse(z.bruikbaar(t))
        self.assertEqual(z.kwartier(t, t), [0.0, 1.0, 2.0])

    def test_scenarios(self):
        z, _ = self.leer(1.0, 1)
        a, b, c = z.kwartier(op("2027-03-01T12:00:00"), z.ontvangen)
        self.assertLess(a, b)
        self.assertLess(b, c)


# Verzonnen winterdag vanaf 11.00 uur: prijzen per kwartier, zon per halfuur (laag, verwacht, hoog; kW), verbruik per uur (W)
KOOPDAG = [.23] * 12 + [.25] * 4 + [.27] * 18 + [.25] * 4 + [.23] * 3 + [.20] * 6 + [.17] * 5
BONUSDAG = [.012] * 23 + [0.0] * 29
HUISDAG = [1300, 1500, 1500, 1450, 1800, 1800, 1750, 1900, 1800, 1700, 1700, 1650, 700]
ZONDAG = [(2.1, 2.8, 2.9), (2.2, 3.1, 3.4), (.8, 2.7, 3.7), (.4, 1.5, 3.4), (.3, 1.0, 3.0), (.2, .7, 3.0), (.2, .5, 3.0), (.1, .4, 3.0),
          (.1, .2, 2.0), (0, .1, 1.0), (0, 0, .1), (0, 0, 0)]


class ZonMetMeting(unittest.TestCase):
    """De verwachte zon is veel hoger dan de gemeten zon: het plan mag dan niet op laden uit zon rekenen."""

    T = op("2026-12-08T11:00:00")

    def maak(self, **inst):
        e = ems(self.T, KOOPDAG, [a + b for a, b in zip(KOOPDAG, BONUSDAG)], plan=False, **inst)
        e.zon.ontvang(self.T, [dict(period_start=datetime.fromtimestamp(self.T + 1800 * n, NL), pv_estimate10=a, pv_estimate=b, pv_estimate90=c)
                               for n, (a, b, c) in enumerate(ZONDAG)], self.T)
        e.verbruik.uur = lambda u, q, *a: HUISDAG[min(max(int(u - self.T) // 3600, 0), 12)] / 1000 * {.8: 1.15, .5: 1, .3: .9}[q]
        return e

    def test_plan_verwacht_geen_overschot_dat_er_niet_is(self):
        e = self.maak()
        p = e.nieuw_plan(self.T + 300, 86)
        self.assertGreater(p["verloop"][0][2], 1000)                    # zonder meting: laden uit zon, volgens Solcast
        for t in range(0, 300, 5):
            e.tik(self.T + t, meting(self.T + t, p1=2000, pv=300, soc=86), {LADEN: (False, 0), ONTLADEN: (False, 0)})
        p = e.nieuw_plan(self.T + 300, 86)
        self.assertEqual([r[2] for r in p["verloop"][:4]], [0, 0, 0, 0])       # met de meting: geen laden uit zon
        self.assertAlmostEqual(p["verloop"][0][8], 2800 - .95 * 2500, delta=2)
        self.assertEqual(p["zon_meting"], dict(gemeten_w=300, verwacht_w=2800, plan_w=425))

    def test_bijstelling_loopt_af_naar_nul(self):
        e = self.maak()
        rijen = [[1.0, 2.0, 3.0]] * 30
        for gemeten, eerste in ((.5, 2 - .95 * 1.5), (2.8, 2 + .95 * .8)):
            r = e.zon.met_meting(rijen, gemeten)
            self.assertAlmostEqual(r[0][1], eerste)
            self.assertAlmostEqual(r[10][1] - 2, (eerste - 2) / 2)              # na 2,5 uur de helft
            self.assertEqual(r[20:], [[1.0, 2.0, 3.0]] * 10)                    # na 5 uur niets meer
            self.assertAlmostEqual(r[0][2], 3 - .95 * 1.5 if gemeten < 2 else 3)  # het hoge scenario daalt mee, maar stijgt niet
            afstand = [abs(x[1] - 2) for x in r]
            self.assertEqual(afstand, sorted(afstand, reverse=True))
        self.assertEqual(e.zon.met_meting(rijen, 2.0), rijen)

    def test_scenarios_blijven_geordend_en_niet_negatief(self):
        e = self.maak()
        import random
        r = random.Random(5)
        for _ in range(3000):
            rijen = [sorted(max(0.0, r.uniform(-1, 6)) for _ in range(3)) for _ in range(24)]
            m = r.choice((0.0, r.uniform(0, 8)))
            for oud, (a, b, c) in zip(rijen, e.zon.met_meting(rijen, m)):
                self.assertTrue(0 <= a <= b <= c, (oud, m, a, b, c))
                self.assertLessEqual(c, max(oud[2], b) + 1e-9)
        rijen = [[1.0, 2.0, 3.0], [.5, 1.0, 1.5], [0.0, 0.0, 0.0]]
        self.assertEqual(e.zon.met_meting(rijen, 5.0)[2], [0.0, 0.0, 0.0])      # na zonsondergang komt er niets bij
        self.assertEqual(e.zon.met_meting([[0.0, 0.0, 0.0]] * 2, .2)[1], [0.0, 0.0, 0.0])
        self.assertEqual(e.zon.met_meting([[0.0, .001, .002]], -.005)[0][1], 0)       # een meter die iets onder nul meldt

    def test_zonder_geldige_meting_geen_bijstelling(self):
        e = self.maak()
        e.tik(self.T, meting(self.T, pv=300), {})
        self.assertEqual(e.pv_nu, 300)
        e.tik(self.T + 70, meting(self.T + 70, pv=(300, self.T)), {})           # 70 s oud, grens 60 s
        self.assertIsNone(e.pv_nu)
        inv = e.plan_invoer(self.T + 70, 86)
        self.assertAlmostEqual(inv["kw"][0]["scen"][1][1] / inv["kw"][0]["h"], 2.8)
        self.assertEqual(inv["zon_meting"], dict(gemeten_w=None, verwacht_w=2800, plan_w=2800))

    def test_korte_wolk_telt_nauwelijks(self):
        for stap in (1, 5, 10):                          # onafhankelijk van hoe vaak er wordt gemeten
            e = self.maak()
            for t in range(0, 600, stap):
                e.tik(self.T + t, meting(self.T + t, pv=3000), {})
            for t in range(600, 611, stap):
                e.tik(self.T + t, meting(self.T + t, pv=0), {})
            self.assertGreater(e.pv_nu, 2650)
            for t in range(620, 1500, stap):
                e.tik(self.T + t, meting(self.T + t, pv=0), {})
            self.assertLess(e.pv_nu, 60)

    def test_verkeerde_instelling_wordt_geweigerd(self):
        for k in (dict(zon_meet=1.2), dict(zon_meet=-.1), dict(zon_meet_s=0), dict(zon_glad_s=0)):
            with self.assertRaises(ValueError):
                Instellingen(**k)


class Reserve(unittest.TestCase):
    """De reserve hoort bij de voorraad die er is: een punt dat dit kwartier niet haalbaar is, telt niet."""

    def test_dal(self):
        from kern.planner import _dal
        v = [5, 4, 3, 4, 5, 6, 5, 4, 3, 2, 1]                                   # dalen bij 2 en bij 10, top bij 5
        self.assertEqual([_dal(v, x, 1) for x in (0, 1, 2, 3, 4, 6, 7, 10)], [2, 2, 2, 2, 2, 10, 10, 10])
        self.assertEqual(_dal([0] * 6, 4, 1), 0)                               # bewaren levert niets op: gebruiken
        self.assertEqual(_dal([0, 1, 2, 3], 3, .5), 0)
        self.assertEqual(_dal([3, 2, 1, 0], 1, .5), 3)
        self.assertEqual((_dal([1, 2], -4, 1), _dal([2, 1], 9, 1)), (0, 1))
        for x in (3 - 1e-12, 3, 3 + 1e-12):                                    # afronding mag de uitkomst niet veranderen
            self.assertAlmostEqual(_dal([5, 4, 3, 2, 1, 2], x, 1), 4)
            self.assertAlmostEqual(_dal([2, 1, 2, 3, 4, 5], x, 1), 1)

    def test_dal_is_het_beste_haalbare_punt(self):
        import random
        from kern.planner import _dal, _lees
        r = random.Random(3)
        for _ in range(4000):
            v = [0.0]
            for _ in range(40):
                v.append(v[-1] + r.choice((-1, 1, -.5, .5, 0)) * r.random())
            x, m = r.uniform(0, 40), r.uniform(.2, 8)
            dal = _dal(v, x, m)
            waar = min(max(dal, max(0.0, x - m)), x)                             # wat dit kwartier met deze reserve bereikt wordt
            beste = min(_lees(v, max(0.0, x - m) + (min(x, m)) * k / 400) for k in range(401))
            self.assertLessEqual(_lees(v, waar), beste + 1e-6)

    def test_huis_wordt_geholpen_als_bewaren_niets_oplevert(self):
        e = ZonMetMeting("maak").maak(zon_meet=0)
        e.huis_nu = 3300
        inv = e.plan_invoer(ZonMetMeting.T + 10, 86)
        p = Planner(e.i).plan(inv["t"], 86, [dict(q) for q in inv["kw"]], 20)
        self.assertGreater(p["verloop"][0][3], 500)                            # het plan ontlaadt in dit kwartier
        self.assertLess(p["reserve"], 85)                                      # anders staat de batterij onnodig stil
        # wat het plan in dit kwartier zelf doet en wat de reserve toelaat, spreken elkaar niet tegen
        for soc in range(12, 96):
            p = Planner(e.i).plan(inv["t"], soc, [dict(q) for q in inv["kw"]], 20)
            if p["verloop"][0][3] > 50:
                self.assertLess(p["reserve"], soc, soc)
            if p["reserve"] >= soc and not p["netladen"]:
                self.assertEqual(p["verloop"][0][3], 0, soc)

    def test_bewaren_blijft_bewaren_als_de_voorraad_stijgt(self):
        p = ems(prijzen=[.20] * 8 + [.60] * 40, soc=40, zon=[.05] * 48).plan
        self.assertGreater(p["reserve"], 45)                                   # goedkoop nu, duur later: ook na bijladen niet ontladen


class Huisverbruik(unittest.TestCase):
    """Het huisverbruik komt uit de netmeter, de opwek en de batterij."""

    def huis(self, t=0, **m):
        e = ems(plan=False)
        e.tik(T0 + t, meting(T0 + t, **m), {})
        return e.huis

    def test_met_de_hand(self):
        # net -50 W, zon 2.000 W, batterij laadt met 800 W
        self.assertAlmostEqual(self.huis(p1=-50, pv=2000, accu=800), 2000 - 50 - 800 / .985, delta=.1)
        self.assertAlmostEqual(self.huis(p1=100, pv=0, accu=-1000), 100 + 981, delta=.1)
        self.assertEqual(self.huis(p1=-500, pv=0), 0)

    def test_onbekend_blijft_onbekend(self):
        self.assertIsNone(self.huis(p1=(None, T0), fase=[0, 0, 0]))
        self.assertIsNone(self.huis(accu=(None, T0)))
        self.assertEqual(self.huis(p1=700, pv=(None, T0)), 700)                 # geen zon verwacht: de ontbrekende opwek is nul
        e = ZonMetMeting("maak").maak()
        t = ZonMetMeting.T
        e.tik(t, meting(t, p1=700, pv=(None, t)), {})
        self.assertEqual((e.huis, e.huis_nu, e.pv_nu), (None, None, None))      # overdag is het huisverbruik dan onbekend

    def test_een_waarde_per_netmeting(self):
        e = ems(plan=False)
        e.tik(T0, meting(T0, p1=700), {})
        e.tik(T0 + 5, meting(T0 + 5, p1=(700, T0), accu=(-600, T0 + 5)), {})     # nieuwe batterijmeting bij een oude netmeting
        self.assertEqual(e.huis, 700)
        e.tik(T0 + 10, meting(T0 + 10, p1=111.4, accu=-600), {})
        self.assertAlmostEqual(e.huis, 700, delta=1)


class Doel15Rustig(unittest.TestCase):
    def test_kleine_omslag_houdt_schakelaar_aan(self):
        e = ems(prijzen=[.6] * 96)
        besluit(e, T0 + 5, p1=1000)
        b = besluit(e, T0 + 15, p1=-480, accu=-520)            # verbruik valt vrijwel weg
        self.assertEqual((b["richting"], b["w"]), (ONTLADEN, 10))
        self.assertGreater(b["wacht_s"], 0)
        self.assertEqual(besluit(e, T0 + 36, p1=-60, accu=-10)["richting"], None)     # zonder tekort hoogstens 20 s
        besluit(e, T0 + 45, p1=1000)
        for n in range(16, 100):
            b = besluit(e, T0 + n, p1=0)
        self.assertIsNone(b["richting"])

    def test_harde_grens_wacht_niet(self):
        e = ems(prijzen=[.6, -.1] + [.6] * 94)
        self.assertEqual(besluit(e, T0 + 880, p1=1000)["richting"], ONTLADEN)
        self.assertIsNone(besluit(e, T0 + 890, p1=0, accu=-1000)["richting"])

    def test_richtingswissel_pas_na_bevestigde_nul(self):
        a = Aandrijving(Instellingen())
        s = lambda l, o, t: {LADEN: (l, t), ONTLADEN: (o, t)}
        a.tik(0, None, 0, (0, 0), s(False, False, 0))
        a.tik(5, None, 0, (0, 5), s(False, False, 5))
        x = a.tik(6, LADEN, 5000, (0, 5), s(False, False, 6))
        self.assertEqual(x, [("vermogen", LADEN, 5000), ("schakel", LADEN, True)])
        x = a.tik(60, ONTLADEN, 1000, (5000, 58), s(True, False, 58))
        self.assertIn(("schakel", LADEN, False), x)
        self.assertNotIn(("schakel", ONTLADEN, True), x)
        self.assertEqual(a.tik(70, ONTLADEN, 1000, (5000, 58), s(False, False, 70)), [])      # nog geen nulmeting
        a.tik(125, ONTLADEN, 1000, (4000, 124), s(False, False, 124))
        self.assertIn("stop_onbevestigd", a.melding)
        x = a.tik(130, ONTLADEN, 1000, (0, 129), s(False, False, 129))
        self.assertIn(("schakel", ONTLADEN, True), x)


class Doel16Uitval(unittest.TestCase):
    def kring(self, prijs, soc, duur=2400, huis=lambda t: 1500, **k):
        e = ems(prijzen=prijs, plan=False, sturen=True)
        i = Installatie(int(T0), huis, k.pop("pv", lambda t: 0), soc=soc, **k)
        sp = []
        br = draai(i, e, duur, spoor=sp)
        return e, i, sp, br

    def test_p1_uitval_stopt_beide_richtingen_en_herstelt(self):
        for prijs, soc in (([.10] * 16 + [.40] * 80, 20), ([.40] * 96, 60)):
            e, i, sp, br = self.kring(prijs, soc, p1_uitval=[(T0 + 600, T0 + 900)])
            self.assertTrue(all(abs(x[1]) < 50 for x in sp if T0 + 700 < x[0] < T0 + 900))
            self.assertGreater(abs(sp[-1][1]), 1000)
            self.assertTrue(any(b["code"] == "meting_netmeting" and b["herstel"] for _, b in br))

    def test_verbinding_omvormer_weg(self):
        e, i, sp, br = self.kring([.10] * 16 + [.40] * 80, 20, uitval=[(T0 + 600, T0 + 740)])
        self.assertGreater(sp[-1][1], 8500)

    def test_opdracht_vervalt_als_besturing_uitvalt(self):
        """Home Assistant valt weg tijdens laden: de opdracht is na hoogstens 323 s vanzelf uit."""
        e, i, sp, br = self.kring([.10] * 16 + [.40] * 80, 20, duur=600)
        self.assertGreater(i.accu, 8000)
        for n in range(400):
            i.stap()
        self.assertEqual(i.accu, 0)

    def test_herstart_hervat_geen_oude_opdracht(self):
        e, i, sp, br = self.kring([.40] * 96, 60, duur=600)
        f = EMS().laad(json.loads(json.dumps(e.bewaar())))
        f.sturen = True
        a, _ = f.tik(i.t + 1, dict(i.m), dict(i.s))
        self.assertEqual(a, STOP)

    def test_zonder_plan_blijft_huisondersteuning(self):
        e = ems(prijzen=[.40] * 96, plan=False)
        b = besluit(e, T0 + 5, p1=1500)
        self.assertEqual((b["richting"], b["planbron"]), (ONTLADEN, "geen plan"))

    def test_oud_plan_geen_netladen_wel_reserve(self):
        e = ems(prijzen=[.05] * 8 + [.6] * 88, soc=30)
        self.assertEqual(besluit(e, T0 + 60, soc=30)["soort"], "net")
        b = besluit(e, T0 + 400, soc=30)
        self.assertNotEqual(b["soort"], "net")
        self.assertEqual(b["planbron"], "laatste geldige reserve")


class VermogenTeruglezen(unittest.TestCase):
    """Een verloren verlaging mag niet blijven staan."""

    def _aan(self, w=9000):
        a = Aandrijving(Instellingen())
        uit = lambda t: {LADEN: (False, t), ONTLADEN: (False, t)}
        a.tik(T0, None, 0, (0, T0), uit(T0))
        a.tik(T0 + 5, None, 0, (0, T0 + 5), uit(T0 + 5))
        x = a.tik(T0 + 10, LADEN, w, (0, T0 + 10), uit(T0 + 10))
        self.assertEqual(x, [("vermogen", LADEN, w), ("schakel", LADEN, True)])
        return a

    def _tik(self, a, t, w, terug, accu=9000):
        return a.tik(T0 + t, LADEN, w, (accu, T0 + t), {LADEN: (True, T0 + t), ONTLADEN: (False, T0 + t)}, True, {LADEN: (terug, T0 + t)})

    def test_verloren_verlaging_wordt_opnieuw_geschreven(self):
        a = self._aan()
        self.assertEqual(self._tik(a, 30, 2000, 9000), [("vermogen", LADEN, 2000)])
        self.assertEqual(self._tik(a, 40, 2000, 9000), [])                               # kan nog onderweg zijn
        self.assertEqual(self._tik(a, 46, 2000, 9000), [("vermogen", LADEN, 2000)])
        self.assertEqual(self._tik(a, 62, 2000, 2000, 2000), [])
        self.assertEqual((a.herschreven, a.teller["herschreven"]), (0, 1))

    def test_te_hoog_vermogen_stopt_ook_bij_netladen(self):
        a = self._aan()
        self._tik(a, 30, 2000, 9000)
        x, t = [], 30
        while a.fase == "aan" and t < 300:
            t += 5
            x += self._tik(a, t, 2000, 9000)
        self.assertLessEqual(t, 80)                                                      # 45 s na de eerste afwijking
        self.assertEqual(x[-4:], STOP)
        self.assertIn("uitgeput", a.melding)

    def test_te_hoog_vermogen_stopt_ook_als_de_opdracht_steeds_wijzigt(self):
        """Een nieuwe opdracht mag de controle niet op nul zetten."""
        i = Installatie(int(T0), lambda t: 1500 if t < T0 + 120 else 250 + 60 * ((t // 10) % 3), lambda t: 0, soc=40)
        e = EMS(Instellingen())
        zet_prijzen(e, T0, [.4] * 96)
        e.sturen = True
        sp = []
        draai(i, e, 300, spoor=sp, tijdens=lambda t, inst, _: setattr(inst, "verlies", 1.0 if t >= T0 + 118 else 0.0))
        stop = next(x[0] - T0 for x in sp if x[0] > T0 + 120 and x[4][-4:] == STOP)
        self.assertLessEqual(stop, 121 + 60)
        self.assertEqual(i.accu, 0)

    def test_goede_terugmelding_geeft_geen_stop(self):
        """Zonder verlies: niet stoppen om het teruggelezen vermogen, in 3 uur wisselend verbruik."""
        r = random.Random(5)
        last = [r.choice([200, 400, 900, 2500, 4000]) for _ in range(400)]
        for zaad in (1, 2):
            i = Installatie(int(T0), lambda t: last[int(t - T0) // 37], lambda t: 0, soc=80, zaad=zaad)
            e = EMS(Instellingen(plan_elke_s=300, plan_geldig_s=600))
            zet_prijzen(e, T0, [.4] * 96)
            e.sturen = True
            draai(i, e, 10800)
            self.assertEqual(e.aandrijving.pauze_tot, 0)
            self.assertLess(e.aandrijving.teller["herschreven"], 15)     # achterhaalde terugmelding; herschrijven is onschadelijk

    def test_te_laag_vermogen_blijft_proberen(self):
        a = self._aan(2000)
        self._tik(a, 30, 9000, 2000, 2000)
        for t in range(35, 235, 5):
            self._tik(a, t, 9000, 2000, 2000)
        self.assertEqual(a.fase, "aan")
        self.assertGreater(a.teller["herschreven"], 8)

    def test_onbekende_terugmelding_verandert_niets(self):
        a = self._aan()
        for t in range(20, 200, 5):
            self.assertEqual(self._tik(a, t, 9000, None), [])

    def test_kring_met_verloren_opdrachten(self):
        """Een op de vijf geschreven vermogens gaat verloren: de fase mag niet lang boven 25 A blijven."""
        for zaad in range(4):
            last = lambda t: 3700 if (t // 300) % 2 else 0
            i = Installatie(int(T0), lambda t: 500 + last(t), lambda t: 0, soc=20, zaad=zaad, verlies=.2, extra_fase=lambda t: (last(t), 0, 0))
            e = EMS(Instellingen(plan_elke_s=300, plan_geldig_s=600))
            zet_prijzen(e, T0, [.05] * 16 + [.6] * 80)
            e.sturen = True
            draai(i, e, 5400)
            self.assertLessEqual(i.langst_25a_s, 60, zaad)
            self.assertGreater(i.som["geladen"], 5)

    def test_stop_wordt_herhaald_zolang_de_batterij_doorloopt(self):
        """De schakelaar leest 'uit', maar het gemeten vermogen blijft: alles opnieuw schrijven, elke 10 en later 30 s."""
        a = self._aan()
        a.tik(T0 + 30, None, 0, (9000, T0 + 30), {LADEN: (True, T0 + 30), ONTLADEN: (False, T0 + 30)})
        herhaald = []
        for t in range(31, 131):
            if a.tik(T0 + t, None, 0, (9000, T0 + t), {LADEN: (False, T0 + t), ONTLADEN: (False, T0 + t)}) == STOP:
                herhaald.append(t)
        self.assertEqual(herhaald, [46, 56, 66, 76, 86, 116])
        self.assertIn("stop_onbevestigd", a.melding)
        self.assertEqual(a.fase, "stopt")

    def test_andere_richting_pas_onder_100_watt(self):
        """Wisselen mag pas als laden en ontladen allebei onder 100 W zijn."""
        for w, fase in ((99, "aan"), (100, "stopt"), (-150, "stopt")):
            a = self._aan()
            uit = lambda t: {LADEN: (False, t), ONTLADEN: (False, t)}
            a.tik(T0 + 30, ONTLADEN, 500, (9000, T0 + 30), {LADEN: (True, T0 + 30), ONTLADEN: (False, T0 + 30)})
            a.tik(T0 + 40, ONTLADEN, 500, (w, T0 + 40), uit(T0 + 40))
            self.assertEqual(a.fase, fase, w)

    def test_stop_zet_ook_het_vermogen_op_nul(self):
        a = self._aan()
        self.assertEqual(a.tik(T0 + 30, None, 0, (9000, T0 + 30), {LADEN: (True, T0 + 30), ONTLADEN: (False, T0 + 30)}), STOP)


class Doel17Eigenaar(unittest.TestCase):
    def test_vrijgave_geweigerd(self):
        e = ems()
        a, t = e.zet_sturen(T0, True, ["automation.centrale_regeling"])
        self.assertEqual((a, e.sturen), ([], False))
        self.assertIn("geweigerd", t)

    def test_intrekken_stopt_tot_bevestigd(self):
        e = ems(prijzen=[.4] * 96, sturen=True)
        e.aandrijving.fase = "aan"
        e.aandrijving.richting = ONTLADEN
        a, _ = e.zet_sturen(T0 + 10, False)
        self.assertEqual(a, STOP)
        a, _ = e.tik(T0 + 25, meting(T0 + 25, accu=-1000), {LADEN: (False, T0 + 25), ONTLADEN: (True, T0 + 25)})     # stop kwam niet aan
        self.assertEqual(a, STOP)
        e.tik(T0 + 40, meting(T0 + 40), {LADEN: (False, T0 + 40), ONTLADEN: (False, T0 + 40)})
        a, _ = e.tik(T0 + 80, meting(T0 + 80), {LADEN: (True, T0 + 80), ONTLADEN: (False, T0 + 80)})
        self.assertEqual(a, [])                                    # daarna geen enkele opdracht meer

    def test_eigen_regelaar_van_de_gebruiker_wordt_niet_geblokkeerd(self):
        """Na uitzetten van dit EMS mogen de eigen automatiseringen sturen zonder ingreep."""
        for wacht in (8, 40, 120):
            for uitval in ((), ((T0 + 600, T0 + 690),)):               # ook als de omvormer 90 s niet antwoordt
                e = ems(prijzen=[.40] * 96, plan=False, sturen=True)
                i = Installatie(int(T0), lambda t: 1500, lambda t: 0, soc=60, uitval=uitval)
                draai(i, e, 600)
                self.assertLess(i.accu, -1000)
                i.voer_uit(e.zet_sturen(i.t, False)[0])
                sp = []
                draai(i, e, wacht, spoor=sp)
                ingreep = []
                for ronde in range(5):                                 # de automatisering zet elke minuut uit, 2 s wachten, aan
                    i.voer_uit([("vermogen", LADEN, 3000), ("schakel", LADEN, False)])
                    draai(i, e, 3, spoor=sp)
                    i.voer_uit([("schakel", LADEN, True)])
                    sp2 = []
                    draai(i, e, 57, spoor=sp2)
                    ingreep.append(sum(len(x[4]) for x in sp2))
                self.assertEqual(ingreep[3:], [0, 0], (wacht, uitval, ingreep))
                if wacht >= 40 and not uitval:
                    self.assertEqual(ingreep, [0] * 5)                 # na bevestigd 'uit' geen enkele ingreep
                self.assertGreater(i.accu, 2900)

    def test_verloop_bevat_verwacht_verbruik_en_zon(self):
        e = ems(prijzen=[.40] * 96)
        self.assertEqual({len(r) for r in e.plan["verloop"]}, {9})
        r = e.plan["verloop"][8]
        inv = e.plan_invoer(T0 + 1, 50)["kw"][8]
        self.assertAlmostEqual(r[7], inv["scen"][1][0] / inv["h"] * 1000, delta=1)
        self.assertAlmostEqual(r[8], inv["scen"][1][1] / inv["h"] * 1000, delta=1)

    def test_klein_geheugen_bewaart_prijsblokkering(self):
        e = ems(prijzen=[-.05, .3], plan=False)
        e.noodstop(T0, "proef")
        f = EMS()
        f.laad_klein(json.loads(json.dumps(e.bewaar_klein(T0 + 10))))
        self.assertIsNotNone(f.regelaar.prijsblokkade(T0 + 10))
        self.assertIsNotNone(f.regelaar.noodstop)

    def test_vreemde_opdracht(self):
        e = ems(prijzen=[.40] * 96, sturen=True)
        for n in range(1, 30):
            e.tik(T0 + n, meting(T0 + n, p1=0), {LADEN: (False, T0 + n), ONTLADEN: (False, T0 + n)})
        a, b = e.tik(T0 + 40, meting(T0 + 40, p1=0), {LADEN: (True, T0 + 40), ONTLADEN: (False, T0 + 40)})
        self.assertIn(("schakel", LADEN, False), a)
        self.assertTrue(any(x["code"] == "vreemd" for x in b))

    def test_handbediening_heeft_eindtijd(self):
        e = ems(prijzen=[.6] * 96)
        with self.assertRaises(ValueError):
            e.regelaar.zet_hand(T0, LADEN, 1000, 0)
        with self.assertRaises(ValueError):
            e.regelaar.zet_hand(T0, LADEN, 1000, 1e6)
        e.regelaar.zet_hand(T0, LADEN, 1000, 60)
        self.assertEqual(besluit(e, T0 + 30, p1=500)["soort"], "hand")
        self.assertEqual(besluit(e, T0 + 61, p1=500)["richting"], ONTLADEN)
        self.assertEqual(e.regelaar.stand, "automatisch")

    def test_vrijgegeven_geeft_geen_opdrachten(self):
        e = ems(prijzen=[.6] * 96, sturen=True)
        e.regelaar.stand = "vrijgegeven"
        alles = []
        for n in range(1, 200):
            alles.append(e.tik(T0 + n, meting(T0 + n), {LADEN: (n > 100, T0 + n), ONTLADEN: (False, T0 + n)})[0])
        self.assertEqual(sum(map(len, alles[60:])), 0)


class Doel18Metingen(unittest.TestCase):
    def test_kw_in_plaats_van_w_en_teken(self):
        e = ems(prijzen=[.6] * 96)
        b = besluit(e, T0 + 5, p1=1.5, fase=[2000, 1500, 1500])
        self.assertIn("fasemeting", b["fout"])
        b = besluit(e, T0 + 15, p1=-28000)
        self.assertEqual(b["w"], 0)

    def test_verlopen_en_ongewijzigd(self):
        e = ems(prijzen=[.6] * 96)
        self.assertEqual(besluit(e, T0 + 100, p1=1500)["richting"], ONTLADEN)
        self.assertEqual(besluit(e, T0 + 200, p1=1500)["richting"], ONTLADEN)              # zelfde waarde, vers gemeld
        self.assertIn("netmeting", besluit(e, T0 + 300, p1=(1500, T0 + 200))["fout"])

    def test_balans_handberekening(self):
        i = Instellingen()
        b = Boekhouding(i, Prijzenboek())
        for n in range(0, 901, 10):       # 2000 W zonneladen, 1000 W opwekrest naar huis
            b.meet(T0 + n, 200, 1970, 3000, i.omzet_laden, i.omzet_ontladen)
        r = b.kw[int(T0)]
        self.assertAlmostEqual(r["huis"], (200 + 3000 - 2000) / 4000, 4)
        self.assertAlmostEqual(r["ref_levering"], 1800 / 4000, 4)
        b = Boekhouding(i, Prijzenboek())
        for n in range(0, 901, 10):       # netladen telt niet als huisverbruik
            b.meet(T0 + n, 9000 / .985 + 400, 9000, 0, i.omzet_laden, i.omzet_ontladen)
        self.assertAlmostEqual(b.kw[int(T0)]["huis"], .1, 3)

    def test_metingen_van_verschillend_moment(self):
        """Een batterij- of opwekmeting die meer dan 45 s naast de netmeting ligt, wordt niet samen gebruikt."""
        e = ems(prijzen=[.40] * 96)
        b = besluit(e, T0 + 100, p1=1500, accu=(0, T0 + 56))
        self.assertEqual(b["richting"], ONTLADEN)
        b = besluit(e, T0 + 200, p1=1500, accu=(0, T0 + 154))
        self.assertIsNone(b["richting"])
        self.assertIn("uit elkaar", b["fout"]["omvormer"])
        b = besluit(e, T0 + 300, p1=1500, pv=(0, T0 + 254))
        self.assertIn("opwekmeting", b["fout"])
        self.assertEqual(b["richting"], ONTLADEN)

    def test_dekking_telt_begin_en_eind_van_het_tijdvak(self):
        """Eén gemeten dag van 21 is geen volledige dekking."""
        i = Instellingen()
        b = Boekhouding(i, Prijzenboek())
        for n in range(0, 86400, 30):
            b.meet(T27 + n, 500, 0, 0, i.omzet_laden, i.omzet_ontladen)
        self.assertAlmostEqual(b.periode(T27, T27 + 21 * 86400)["dekking"], 1 / 21, 3)
        self.assertAlmostEqual(b.periode(T27 - 20 * 86400, T27 + 86400)["dekking"], 1 / 21, 3)
        self.assertAlmostEqual(b.dagrapport(T27 + 86400 + 60, -1)["dekking"], 1, 2)
        b = Boekhouding(i, Prijzenboek())
        for n in range(43200, 86400, 30):          # pas om 12.00 uur begonnen
            b.meet(T27 + n, 500, 0, 0, i.omzet_laden, i.omzet_ontladen)
        self.assertAlmostEqual(b.dagrapport(T27 + 86400 + 60, -1)["dekking"], .5, 2)

    def test_meetgat_tellerreset_en_verschil(self):
        i = Instellingen()
        b = Boekhouding(i, Prijzenboek())
        for n in [*range(0, 3600, 10), *range(5400, 7200, 10)]:
            b.meet(T0 + n, 1000, 0, 0, i.omzet_laden, i.omzet_ontladen)
        b.tellers(T0, afname=100.0)
        b.tellers(T0 + 7100, afname=102.0)
        r = b.dagrapport(T0 + 7200)
        self.assertLess(r["dekking"], .8)
        self.assertFalse(r["controle"]["afname"]["akkoord"])
        self.assertFalse(r["volledig"])
        self.assertIn("meetgat langer dan 60 s", r["afgewezen"])
        b.tellers(T0 + 7150, afname=3.0)
        self.assertEqual(b.dagrapport(T0 + 7200)["controle"]["afname"]["resets"], 1)


class Doel19Profiel(unittest.TestCase):
    def test_nullen_en_onmogelijk_tellen_niet(self):
        v = Verbruik()
        for w in (0, -1, 50, None, "x"):
            self.assertFalse(v.leer(T0, w))

    def test_leert_en_houdt_foutmaat_bij(self):
        v = Verbruik()
        v.met_airco = False
        r = random.Random(1)
        for u in range(24 * 40):
            t = T0 + 3600 * u
            v.leg_vast(t)
            v.leer(t, .5 + .5 * (lokaal(t).hour in (18, 19)) + r.uniform(-.1, .1))
        self.assertAlmostEqual(v.uur(T0 + 86400 * 40 + 3600 * 18, .5), 1.0, delta=.08)
        f = v.foutmaat()
        self.assertEqual(f["status"], "ok")
        self.assertLess(f["mae"], .1)
        self.assertLess(abs(f["boven_p80"] - .2), .12)

    def test_te_weinig_data_is_herkenbaar(self):
        v = Verbruik()
        self.assertEqual((v.geleerd(), v.foutmaat()["status"]), (0, "nog te weinig uren"))


class Doel20Bewaking(unittest.TestCase):
    def test_aantal_meldingen_is_gelijk_aan_de_lijst(self):
        """Een melding die nog in de wachttijd zit, telt niet mee."""
        w = Bewaking()
        w.toestand(T0, "a", True, "tekst", na_s=60)
        self.assertEqual((w.status()["aantal"], w.status()["actief"]), (0, []))
        w.toestand(T0 + 61, "a", True, "tekst", na_s=60)
        self.assertEqual((w.status()["aantal"], len(w.status()["actief"])), (1, 1))

    def test_opdracht_zonder_vermogen_begrensd(self):
        """Buiten gepland netladen: hoogstens vijf herhalingen, dan pauze en melding."""
        e = ems(prijzen=[.40] * 96, plan=False, sturen=True)
        i = Installatie(int(T0), lambda t: 1500, lambda t: 0, soc=60, stil=[(T0, T0 + 1500)])
        sp = []
        br = draai(i, e, 1400, spoor=sp)
        self.assertTrue(any(b["code"] == "uitvoering" for _, b in br))
        rust = [x for x in sp if e.i.pauze_s and not x[4]]
        aan = sum(a[0] == "schakel" and a[2] for x in sp for a in x[4])
        self.assertLessEqual(aan, 14)
        br = draai(i, e, 900)
        self.assertLess(i.accu, -1000)
        self.assertTrue(any(b["code"] == "uitvoering" and b["herstel"] for _, b in br))

    def test_netladen_blijft_proberen(self):
        """Gepland netladen wordt herhaald zolang het plan geldig is, met melding."""
        e = ems(prijzen=[.10] * 16 + [.40] * 80, plan=False, sturen=True)
        i = Installatie(int(T0), lambda t: 500, lambda t: 0, soc=20, stil=[(T0, T0 + 1500)])
        br = draai(i, e, 1700)
        self.assertGreater(i.accu, 8500)
        self.assertTrue(any(b["code"] == "uitvoering" for _, b in br))

    def test_netladen_begrensd_als_dat_is_ingesteld(self):
        e = ems(prijzen=[.10] * 16 + [.40] * 80, plan=False, sturen=True, netladen_volhouden=False)
        i = Installatie(int(T0), lambda t: 500, lambda t: 0, soc=20, stil=[(T0, T0 + 900)])
        br = draai(i, e, 800)
        self.assertGreater(e.aandrijving.pauze_tot, T0)
        self.assertTrue(any("pauze" in b["tekst"] for _, b in br))

    def test_bijladen_op_de_ondergrens_is_begrensd(self):
        """Bijladen herhaalt begrensd. Alleen gepland netladen mag onbeperkt herhalen."""
        e = ems(prijzen=[.40] * 96, plan=False, sturen=True)
        i = Installatie(int(T0), lambda t: 500, lambda t: 0, soc=9, stil=[(T0, T0 + 3600)])
        sp = []
        br = draai(i, e, 3600, spoor=sp)
        aan = [x[0] for x in sp for a in x[4] if a[0] == "schakel" and a[2]]
        print("bijladen zonder vermogen:", len(aan), "inschakelingen in een uur")
        self.assertTrue(any("pauze" in b["tekst"] for _, b in br))
        self.assertGreaterEqual(max(b - a for a, b in zip(aan, aan[1:])), e.i.pauze_s)
        for a in aan:                              # hoogstens 1 + 5 inschakelingen per reeks
            self.assertLessEqual(sum(a <= b < a + e.i.pauze_s for b in aan), 6)
        self.assertFalse(any(x[3]["volhouden"] for x in sp))

    def test_alternatief_bij_beslissing(self):
        e = ems(prijzen=[.05] * 4 + [.6] * 92, soc=30)
        self.assertIn("verschil met niet netladen", [x for x in e.bewaking.log if x[1] == "plan"][-1][2])


class Doel21Geldtellers2027(unittest.TestCase):
    """Teruglevering telt zonder btw. Het plan houdt zijn eigen prijzen."""
    def boek(self, t, eb, epex=.10, licht=True, uur=.0165289):
        r = regel(t, (epex + uur) * 1.21 + eb * 1.21)
        r.update(price_tax_excluded=dict(amount=round((epex + uur) * 1.21e7)), epex_price=epex, return_price_base=epex,
                 return_price=(epex + uur) * 1.1 if licht else epex)
        p = Prijzenboek()
        p.ontvang(t, [r])
        b = Boekhouding(Instellingen(), p)
        b.levering_begin = {2026: 0.0, 2027: 0.0}
        return p, b

    def rij(self, af=0., lev=0., raf=0., rlev=0.):
        return dict(afname=af, levering=lev, ref_afname=raf, ref_levering=rlev, geladen=0.)

    def test_met_de_hand(self):
        for eb in (.09161, .08802):                       # twee tarieven voor de energiebelasting
            p, b = self.boek(T27, eb)
            x = b._bedragen(int(T27), self.rij(af=2, lev=1, raf=1, rlev=3), 0.0)
            koop, zon = (.10 + .0165289 + eb) * 1.21, .1165289 * 1.1
            self.assertAlmostEqual(x[0], 2 * koop - zon, 6)
            self.assertAlmostEqual(x[1], koop - 3 * zon, 6)

    def test_boven_de_bonusgrens(self):
        p, b = self.boek(T27, .09161)
        self.assertAlmostEqual(b._bedragen(int(T27), self.rij(lev=1), 7500.0)[0], -.10, 6)

    def test_plan_houdt_zijn_prijzen(self):
        p, b = self.boek(T27, .09161)
        x = p.tarief(int(T27))
        b._bedragen(int(T27), self.rij(lev=1), 0.0)
        self.assertEqual(x, p.tarief(int(T27)))
        self.assertAlmostEqual(x["koop"], (.10 + .0165289 + .09161) * 1.21, 6)
        self.assertAlmostEqual(x["zon"], .1165289 * 1.1 * 1.21, 6)

    def test_2026_ongewijzigd(self):
        t = op("2026-12-31T23:45:00")
        p, b = self.boek(t, .09161)
        for o in (False, True):
            self.assertEqual(p.boektarief(int(t), o), p.tarief(int(t), o))

    def test_kleine_negatieve_beursprijs(self):
        p, b = self.boek(T27, .09161, epex=-.01)
        self.assertAlmostEqual(p.boektarief(int(T27))["zon"], -.01, 6)
        self.assertTrue(p.boektarief(int(T27))["betwist"])

    def test_afname_volgt_de_prijslijst(self):
        p, b = self.boek(T27, .08802)
        self.assertEqual(p.boektarief(int(T27))["koop"], p.tarief(int(T27))["koop"])
        self.assertIsNone(p.boektarief(int(T27 + 900)))


class Doel21Rapport(unittest.TestCase):
    def test_dag_met_de_hand(self):
        i = Instellingen()
        p = Prijzenboek()
        b = Boekhouding(i, p)
        p.ontvang(T27, [regel(T27, .20, .08, .08, .06), regel(T27 + 900, .40, .10, .10, .08)])
        b.levering_begin[2027] = 0.0
        for n in range(0, 1801, 10):
            if n < 900:
                b.meet(T27 + n, 4000 / .985 + 400, 4000, 0, i.omzet_laden, i.omzet_ontladen)       # netladen, huis 400 W
            else:
                b.meet(T27 + n, 0, -1000 / .981, 0, i.omzet_laden, i.omzet_ontladen)               # huis 1000 W uit batterij
        s = b.dagrapport(T27 + 1800)
        self.assertAlmostEqual(s["rekening"], (4000 / .985 + 400) / 4000 * .20, 3)
        self.assertAlmostEqual(s["zonder_batterij"], .1 * .20 + .25 * .40, 3)
        self.assertAlmostEqual(s["slijtage"], .02, 4)

    def test_late_prijs_wordt_herboekt(self):
        i, p = Instellingen(), Prijzenboek()
        b = Boekhouding(i, p)
        for n in range(0, 901, 10):
            b.meet(T27 + n, 1000, 0, 0, i.omzet_laden, i.omzet_ontladen)
        self.assertAlmostEqual(b.dagrapport(T27 + 900)["ongewaardeerd_kwh"], .25, 3)
        p.ontvang(T27 + 1000, [regel(T27, .20, .08, .08)])
        s = b.dagrapport(T27 + 900)
        self.assertAlmostEqual(s["ongewaardeerd_kwh"], 0, 3)
        self.assertAlmostEqual(s["rekening"], .05, 3)

    def test_voorraadcorrectie_en_minimumeis(self):
        i, p = Instellingen(), Prijzenboek()
        b = Boekhouding(i, p)
        p.ontvang(T27, [regel(T27 + 900 * n, .20, .08, .08) for n in range(100)])
        b.zet_voorraad(T27, 2.0, .2)
        for n in range(0, 86400, 30):
            b.meet(T27 + n, 1100, 0, 0, i.omzet_laden, i.omzet_ontladen)
        b.zet_voorraad(T27 + 86000, 12.0, .2)
        m = b.maandrapport(T27 + 86400)
        self.assertAlmostEqual(m["voorraad"], 2.0, 6)
        self.assertAlmostEqual(m["modelkosten"], m["rekening"] + m["slijtage"] - 2.0, 6)

    def _maand(self, dagen, kosten=.05, van=0, zonder_prijs=0):
        """Januari 2027 met een huis van 400 W; de batterij dekt alles, behalve als kosten hoger zijn."""
        i, p = Instellingen(), Prijzenboek()
        b = Boekhouding(i, p)
        t0 = op("2027-01-01T00:00:00")
        p.ontvang(t0, [regel(t0 + 900 * n, .20, .08, .08) for n in range(96 * 31) if n >= zonder_prijs])
        for n in range(van * 86400, dagen * 86400 + 1, 60):
            if n % 900 == 0 and n < 31 * 86400:
                b.zet_voorraad(t0 + n, 5.0, .2)
            b.meet(t0 + n, 400 if kosten > 0 else 0, 0 if kosten > 0 else -400 / .981, 0, i.omzet_laden, i.omzet_ontladen)
        return b, t0

    def test_lopende_maand_krijgt_geen_oordeel(self):
        """Ook na een volle dag staat de maand niet op gehaald."""
        for dagen in (1, 30):
            b, t0 = self._maand(dagen, kosten=0)
            m = b.maandrapport(t0 + dagen * 86400)
            self.assertEqual(m["eis"], "maand loopt nog")
            self.assertGreater(m["voordeel"], 0)               # voorlopige uitkomst blijft wel zichtbaar

    def test_afgesloten_maand(self):
        nu = op("2027-02-01T00:00:30")
        b, _ = self._maand(31, kosten=0)
        self.assertEqual((b.maandrapport(nu, 1)["eis"], b.maandrapport(nu, 1)["ontbreekt"]), ("gehaald", []))
        b.sluit_maand(nu)
        self.assertEqual(b.maanden["2027-01"]["eis"], "gehaald")
        self.assertAlmostEqual(b.maanden["2027-01"]["zonder_batterij"], .4 * 24 * 31 * .2, 2)
        b.snoei(nu + 20 * 86400)                               # na 35 dagen blijft het vastgelegde oordeel staan
        b.sluit_maand(nu + 20 * 86400)
        self.assertEqual(b.maanden["2027-01"]["eis"], "gehaald")
        b, _ = self._maand(31, kosten=1)                       # batterij doet niets: niet goedkoper
        self.assertEqual(b.maandrapport(nu, 1)["eis"], "niet gehaald")

    def test_onvolledige_maand_met_reden(self):
        nu = op("2027-02-01T00:00:30")
        for k, tekst in ((dict(dagen=1), "gemeten"), (dict(dagen=31, van=10), "begin van de maand"), (dict(dagen=20), "eind van de maand"),
                         (dict(dagen=31, zonder_prijs=8), "zonder prijs")):
            m = self._maand(**k)[0].maandrapport(nu, 1)
            self.assertEqual(m["eis"], "onvolledig")
            self.assertTrue(any(tekst in x for x in m["ontbreekt"]), (tekst, m["ontbreekt"]))
        b, t0 = self._maand(31)
        b.tellers(t0 + 5, afname=100.0)
        b.tellers(t0 + 80000, afname=500.0)                    # meter telt 400 kWh, de boekhouding 298 kWh
        self.assertEqual(b.maandrapport(nu, 1)["eis"], "onvolledig")

    def test_maandwissel_via_het_uurwerk(self):
        b, t0 = self._maand(31, kosten=0)
        e = ems(t0=t0 + 30 * 86400, plan=False)
        b.prijzen, e.boek = e.prijzen, b
        e.neem_prijzen(t0, [regel(t0 + 900 * n, .20, .08, .08) for n in range(96 * 31)])
        for u in range(23, 26):
            e.uurwerk(t0 + 30 * 86400 + u * 3600 + 20)
        self.assertEqual(e.boek.maanden["2027-01"]["eis"], "gehaald")

    def test_snoeien_houdt_totaal_gelijk(self):
        i, p = Instellingen(), Prijzenboek()
        b = Boekhouding(i, p)
        p.ontvang(T27, [regel(T27 + 900 * n, .20, .08, .08) for n in range(8)])
        for n in range(0, 7200, 10):
            b.meet(T27 + n, 0, -1000, 0, i.omzet_laden, i.omzet_ontladen)
        voor = b.totaal_besparing()
        b.snoei(T27 + 86400 * 40)
        self.assertEqual(len(b.kw), 0)
        self.assertAlmostEqual(b.totaal_besparing(), voor, 3)


class Doel22Vrijgave(unittest.TestCase):
    def test_schaduw_geeft_nooit_een_actie(self):
        e = ems(prijzen=[.10] * 8 + [.40] * 40 + [-.05] * 8 + [.4] * 40, soc=20)
        r = random.Random(3)
        for n in range(0, 86000, 60):
            t = T0 + n
            if e.wil_plan(t) == "nieuw kwartier":
                e.nieuw_plan(t, 50)
            p = r.uniform(-4000, 5000)
            a, _ = e.tik(t, meting(t, p1=p, pv=max(0, -p), soc=r.randint(5, 97)), {LADEN: (False, t), ONTLADEN: (False, t)})
            self.assertEqual(a, [])

    def test_schaduwbatterij_rekent_mee_zonder_opdracht(self):
        """Echte batterij staat stil; de denkbeeldige dekt het huis. De vergelijking toont het verschil."""
        e = ems(prijzen=[.40] * 192, soc=80)
        for n in range(0, 87300, 30):
            t = T0 + n
            if e.wil_plan(t) == "nieuw kwartier":
                e.nieuw_plan(t, e.laadstand())
            a, _ = e.tik(t, meting(t, p1=500, accu=0, soc=80), {LADEN: (False, t), ONTLADEN: (False, t)})
            self.assertEqual(a, [])
            if n % 900 == 0:
                e.voorraad(t, 80)
        v = e.vergelijking(T0 + 87300)
        self.assertEqual(v["status"], "berekening")
        self.assertAlmostEqual(v["zonder_batterij"], 12 * .40, delta=.1)
        voorraad = (80 - e.schaduw.soc) * .2 * e.plan["kosten"]["eindprijs"]
        rest = e.boek_schaduw.periode(0, 1 << 40)["afname"]            # importmarge en aanloop blijven netafname
        self.assertAlmostEqual(v["verschil"], (12.1 - rest) * .40 - voorraad, delta=.1)
        self.assertAlmostEqual(e.schaduw.soc, 80 - (12 / .981 + .96) / .2, delta=5)

    def test_opslag_is_json_en_volledig(self):
        e = ems()
        a = json.loads(json.dumps(e.bewaar()))
        b = json.loads(json.dumps(EMS().laad(a).bewaar()))
        self.assertEqual({k: v for k, v in b.items() if k != "schaduw"}, {k: v for k, v in a.items() if k != "schaduw"})

    def test_kern_gebruikt_alleen_standaardbibliotheek(self):
        import ast
        import glob
        toegestaan = {"collections", "datetime", "math", "zoneinfo", "dataclasses", "basis", "aandrijving", "bewaking", "boekhouding",
                      "instellingen", "schaduw", "planner", "prijzen", "prognose", "regelaar", ""}
        for f in glob.glob(os.path.join(HIER, "..", "custom_components", "thuis_ems", "kern", "*.py")):
            for n in ast.walk(ast.parse(pathlib.Path(f).read_text(encoding="utf-8"))):
                if isinstance(n, ast.Import):
                    self.assertTrue(all(x.name in toegestaan for x in n.names), f)
                elif isinstance(n, ast.ImportFrom):
                    self.assertIn(n.module or "", toegestaan, f)


if __name__ == "__main__":
    unittest.main(verbosity=1)
