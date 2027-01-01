"""Leest Home Assistant, laat de kern beslissen en voert de acties uit."""
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta

from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store

from .kern.aandrijving import LADEN, ONTLADEN, Aandrijving
from .kern.basis import KW, NL, getal, lokaal
from .kern.ems import EMS, reken_plan
from .kern.instellingen import Instellingen

LOG = logging.getLogger(__name__)
SIGNAAL = "thuis_ems_nieuw"
FACTOR = {"W": 1, "kW": 1000, "A": 1, "V": 1, "%": 1, "°C": 1, "kWh": 1, "Wh": .001, "MWh": 1000}
SOORT = {"W": "vermogen", "kW": "vermogen", "A": "stroom", "V": "spanning", "%": "deel", "°C": "temperatuur",
         "kWh": "energie", "Wh": "energie", "MWh": "energie"}
KOPIEEN = 14
INGETROKKEN = "opdracht is ingetrokken"


class Koppeling:
    def __init__(self, hass, conf):
        self.hass, self.c = hass, conf
        self.b, self.o = conf["bronnen"], conf["omvormer"]
        extra = dict(conf["instellingen"])
        for k, v in extra.items():
            if isinstance(v, list):
                extra[k] = tuple(tuple(x) if isinstance(x, list) else x for x in v)
        self.ems = EMS(Instellingen(**extra))
        self.ems.verbruik.met_airco = "airco_teller" in self.b
        self.store = Store(hass, 1, "thuis_ems", atomic_writes=True)                  # klein, elke 5 minuten en bij elke bediening
        self.store_groot = Store(hass, 1, "thuis_ems_boekhouding", atomic_writes=True)  # leerdata en kwartieren, elk uur
        self.laatste_groot = time.time()
        self.rij = asyncio.Queue()
        self.af = []
        self.loopt = False
        self.plant = False
        self.laatste_tik = 0.0
        self.laatste_save = 0.0
        self.laatste_minuut = 0
        self.vak = "onbekend"            # tijdvakken in de omvormer
        self.schakelfout = None
        self.eigen = {}                  # richting -> (stand, tijd) van de eigen laatste schakelactie
        self.airco_heel_uur = True
        self.push = {}
        self.hand_w, self.hand_min = 1000.0, 30.0
        self.overname = None
        self.rekentijd = {}
        self.eenheidfout = {}

    # ================= opslag =================
    async def laad(self):
        d, g = await self.store.async_load(), await self.store_groot.async_load()
        if g:
            self.ems.laad(g["ems"])
        if d:
            self.ems.laad_klein(d["ems"])
            # vrijgave blijft over een herstart bestaan, maar begint altijd met bevestigd stoppen (doel 16)
            self.hervat = bool(d.get("sturen"))
        j = lokaal(time.time()).year
        v = self.c.get("teruggeleverd_dit_jaar_kwh")
        if v is not None:
            self.ems.boek.levering_begin.setdefault(j, v)
            self.ems.boek_schaduw.levering_begin.setdefault(j, v)

    hervat = False
    wacht_tik = None                     # geplande regelstap na een nieuw telegram

    def _inhoud(self):
        return dict(ems=self.ems.bewaar(), sturen=self.ems.sturen, t=time.time())

    async def bewaar(self, groot=False):
        nu = self.laatste_save = time.time()
        await self.store.async_save(dict(ems=self.ems.bewaar_klein(nu), sturen=self.ems.sturen, t=nu))
        if groot or nu - self.laatste_groot > 3600:
            self.laatste_groot = nu
            await self.store_groot.async_save(self._inhoud())

    def _map(self):
        return self.hass.config.path("thuis_ems_kopie")

    async def kopieer(self):
        """Dagelijkse kopie van stand, prijzen, leerdata en boekhouding (doel 22)."""
        d, naam = self._inhoud(), f"thuis_ems_{lokaal(time.time()):%Y-%m-%d_%H%M%S}.json"

        def schrijf():
            os.makedirs(self._map(), exist_ok=True)
            with open(os.path.join(self._map(), naam), "w", encoding="utf-8") as f:
                json.dump(d, f)
            for oud in sorted(x for x in os.listdir(self._map()) if x.startswith("thuis_ems_"))[:-KOPIEEN]:
                os.remove(os.path.join(self._map(), oud))
        await self.hass.async_add_executor_job(schrijf)
        return naam

    async def herstel(self, bestand):
        """Zet een kopie terug. Eerst stoppen; de vrijgave wordt niet teruggezet."""
        if os.path.basename(bestand) != bestand:
            raise ValueError("alleen een bestandsnaam uit de map thuis_ems_kopie")
        pad = os.path.join(self._map(), bestand)

        def lees():
            with open(pad, encoding="utf-8") as f:
                return json.load(f)
        d = await self.hass.async_add_executor_job(lees)
        if d["ems"].get("versie", "")[:4] != "0.33":
            raise ValueError("kopie hoort bij een andere versie")
        await self.zet_sturen(False)
        nood = self.ems.regelaar.noodstop
        nieuw = EMS(self.ems.i).laad(d["ems"])
        nieuw.verbruik.met_airco = self.ems.verbruik.met_airco
        nieuw.regelaar.noodstop = nood or nieuw.regelaar.noodstop
        self.ems = nieuw
        await self.bewaar(True)

    # ================= start en stop =================
    async def start(self):
        for e in [self.b["prijzen"], self.b.get("marktprijzen"), *self.b["zon"]]:
            if e:
                self._prijzen_en_zon(e)
                self.af.append(async_track_state_change_event(self.hass, e, self._bron_gewijzigd))
        self.af.append(async_track_state_change_event(self.hass, self.b["net"], self._net_gewijzigd))
        self.af.append(async_track_state_change_event(
            self.hass, [*self.b["fase_vermogen"], *self.b["fase_stroom"], *self.b["fase_spanning"]], self._fase_gewijzigd))
        self.af.append(async_track_time_interval(self.hass, self._klok, timedelta(seconds=1)))
        self.werker = self.hass.async_create_background_task(self._werk(), "thuis_ems opdrachten")
        self.loopt = True
        if self.hervat:
            t = await self.zet_sturen(True)
            LOG.warning("Thuis EMS hervat na herstart: %s", t)

    async def stop(self, _=None, vrijgave=True):
        """Bij afsluiten, herladen of verwijderen gaan beide richtingen uit en wordt alles bewaard.
        vrijgave=False trekt ook de vrijgave in: na gewijzigde instellingen moet de gebruiker het sturen opnieuw aanzetten."""
        if not self.loopt:
            return
        self.loopt = False
        for f in self.af:
            f()
        self.af = []
        if self.wacht_tik:
            self.wacht_tik.cancel()
        if hasattr(self, "werker"):
            self.werker.cancel()             # eerst de schrijver stoppen: die mag na deze stop niets meer inschakelen
        if self.ems.sturen or self.ems.afbouw:
            await self._voer(Aandrijving.UIT)
        if not vrijgave:
            self.ems.sturen = False
        await self.bewaar(True)

    # ================= lezen =================
    def _lees(self, e, soort):
        """(waarde, meetmoment). Onbekend, geen getal of een verkeerde eenheid geeft None (doel 18)."""
        s = self.hass.states.get(e)
        if s is None:
            return None, 0.0
        eenheid = s.attributes.get("unit_of_measurement")
        v = getal(s.state)
        if SOORT.get(eenheid) != soort:
            if v is not None:
                self.eenheidfout[e] = f"{e}: eenheid {eenheid} in plaats van {soort}"
            return None, s.last_reported.timestamp()
        self.eenheidfout.pop(e, None)
        return (None if v is None else v * FACTOR[eenheid]), s.last_reported.timestamp()

    def metingen(self):
        b, m = self.b, {}
        m["p1"] = self._lees(b["net"], "vermogen")
        for n in range(3):
            m[f"fase{n + 1}"] = self._lees(b["fase_vermogen"][n], "vermogen")
            m[f"stroom{n + 1}"] = self._lees(b["fase_stroom"][n], "stroom")
            m[f"spanning{n + 1}"] = self._lees(b["fase_spanning"][n], "spanning")
        m["pv"] = self._lees(b["opwek"], "vermogen")
        v, t = self._lees(b["batterij_vermogen"], "vermogen")
        m["accu"] = (None if v is None else -v if b["batterij_ontladen_positief"] else v, t)
        m["soc"] = self._lees(b["laadstand"], "deel")
        m["bms_v"] = self._lees(b["bms_spanning"], "spanning")
        m["bms_laad_a"] = self._lees(b["bms_laadstroom"], "stroom")
        m["bms_ontlaad_a"] = self._lees(b["bms_ontlaadstroom"], "stroom")
        m["temp"] = self._lees(b["temperatuur"], "temperatuur")
        return m

    def schakelaars(self):
        u = {}
        for r, e in ((LADEN, self.o["laden_schakelaar"]), (ONTLADEN, self.o["ontladen_schakelaar"])):
            s = self.hass.states.get(e)
            u[r] = (None, 0.0) if s is None or s.state not in ("on", "off") else (s.state == "on", s.last_reported.timestamp())
        return u

    def ingesteld(self):
        """Vermogen per richting zoals Home Assistant het uit de omvormer teruggeeft."""
        return {r: self._lees(self.o[f"{r}_vermogen"], "vermogen") for r in (LADEN, ONTLADEN)}

    def onbereikbaar(self):
        """Schakelaars, vermogens of eindtijden die nu niet te bedienen zijn. Zonder deze is stoppen niet zeker."""
        o, weg = self.o, []
        for soort, lijst in (("schakelaar", (o["laden_schakelaar"], o["ontladen_schakelaar"])), ("getal", (o["laden_vermogen"], o["ontladen_vermogen"])),
                             ("tijd", (*o["laden_eindtijden"], *o["ontladen_eindtijden"]))):
            for e in lijst:
                s = self.hass.states.get(e)
                if s is None or s.state in ("unknown", "unavailable", "none", "") or soort == "schakelaar" and s.state not in ("on", "off") \
                        or soort == "getal" and getal(s.state) is None:
                    weg.append(e)
        return weg

    def _som(self, lijst):
        w = [self._lees(e, "energie")[0] for e in lijst]
        return sum(w) if w and all(x is not None for x in w) else None

    def buiten(self):
        """Eerste geldige buitentemperatuur; wijkt die meer dan 5 graden af van de tweede bron, dan de tweede."""
        w = [v for v, _ in (self._lees(e, "temperatuur") for e in self.b["buitentemperatuur"]) if v is not None and -30 <= v <= 45]
        return None if not w else w[1] if len(w) > 1 and abs(w[0] - w[1]) > 5 else w[0]

    def airco_aan(self):
        s = self.hass.states.get(self.b["airco"]) if "airco" in self.b else None
        return True if s is None or s.state in ("unknown", "unavailable") else s.state == "heat"

    def concurrenten(self):
        """Andere regelingen die de batterij kunnen aansturen en nu aan staan."""
        return [e for e in self.c["concurrenten"] if (s := self.hass.states.get(e)) and s.state == "on"]

    def blokkade(self):
        e = self.c.get("externe_noodstop")
        s = self.hass.states.get(e) if e else None
        if s and s.state == "on":
            return f"externe noodstop {e}"
        weg = self.onbereikbaar()
        if weg:
            return "omvormer niet te bedienen: " + ", ".join(weg)
        return None

    # ================= tonen =================
    def metinglijst(self):
        """[sleutel, naam, entiteit, waarde, eenheid, tijd, hoogste ouderdom in s] van alle echte metingen."""
        b, i, m = self.b, self.ems.i, self.ems.m_echt
        fase = [(f"{s}{n}", f"{naam} fase {n}", b[bron][n - 1], e, i.oud_fase) for s, naam, bron, e in (
            ("fase", "vermogen", "fase_vermogen", "W"), ("stroom", "stroom", "fase_stroom", "A"), ("spanning", "spanning", "fase_spanning", "V"))
            for n in (1, 2, 3)]
        lijst = [("p1", "net", b["net"], "W", i.oud_p1_stop), *fase, ("pv", "zon", b["opwek"], "W", i.oud_pv),
                 ("accu", "batterij", b["batterij_vermogen"], "W", i.oud_omvormer), ("soc", "laadstand", b["laadstand"], "%", i.oud_omvormer),
                 ("bms_v", "BMS-spanning", b["bms_spanning"], "V", i.oud_bms), ("bms_laad_a", "BMS-laadgrens", b["bms_laadstroom"], "A", i.oud_bms),
                 ("bms_ontlaad_a", "BMS-ontlaadgrens", b["bms_ontlaadstroom"], "A", i.oud_bms),
                 ("temp", "temperatuur omvormer", b["temperatuur"], "°C", i.oud_temp)]
        return [[s, naam, e, *m.get(s, (None, 0.0))[:1], eenheid, m.get(s, (None, 0.0))[1], grens] for s, naam, e, eenheid, grens in lijst]

    def waarde(self, sleutel):
        """Echte meting als zij niet te oud is, anders None."""
        nu = time.time()
        return next((w for s, _, _, w, _, t, grens in self.metinglijst() if s == sleutel and w is not None and nu - t <= grens), None)

    def kwartieren(self, uren=24):
        """Gemeten kwartieren: [begin, netafname, teruglevering, zon, huis, geladen, ontladen (kWh), afnameprijs, gemeten deel]."""
        nu, uit = time.time(), []
        for k in sorted(self.ems.boek.kw):
            if k > nu - uren * 3600:
                r, p = self.ems.boek.kw[k], self.ems.prijzen.rij.get(k)
                uit.append([k, *(round(r[v], 3) for v in ("afname", "levering", "opwek", "huis", "geladen", "ontladen")),
                            round(p["vol"], 4) if p else None, round(min(1.0, r["gemeten_s"] / KW), 2)])
        return uit

    # ================= gebeurtenissen =================
    def _prijzen_en_zon(self, e):
        nu, s = time.time(), self.hass.states.get(e)
        if s is None:
            return
        try:
            if e == self.b["prijzen"]:
                self.ems.neem_prijzen(nu, s.attributes.get("forecast"))
            elif e == self.b.get("marktprijzen"):
                markt, vorig = {}, None
                for t, p in zip(s.attributes.get("times") or [], s.attributes.get("prices") or []):
                    x = datetime.fromisoformat(str(t))
                    x = int((x if x.tzinfo else x.replace(tzinfo=NL)).timestamp())
                    if vorig is not None and x <= vorig:
                        x = vorig + KW          # dubbel uur bij de overgang naar wintertijd
                    markt[x], vorig = p, x
                self.ems.neem_markt(nu, markt)
            else:
                self.ems.neem_zon(nu, s.attributes.get("detailedForecast"), s.last_reported.timestamp())
        except (ValueError, TypeError, KeyError, AttributeError) as f:
            LOG.warning("Thuis EMS kan %s niet verwerken: %r", e, f)

    @callback
    def _bron_gewijzigd(self, ev):
        self._prijzen_en_zon(ev.data["entity_id"])

    @callback
    def _net_gewijzigd(self, ev):
        """Wachten op de fasewaarden van hetzelfde telegram: die kunnen iets later komen.
        Blijven zij uit, bijvoorbeeld omdat geen enkele fase veranderde, dan volgt de regelstap na 1,2 s."""
        self._plan_tik(1.2)

    @callback
    def _fase_gewijzigd(self, ev):
        """De negen fasewaarden komen binnen enkele milliseconden na elkaar."""
        self._plan_tik(.05)

    def _plan_tik(self, s):
        """Eén regelstap per telegram: een eerder moment vervangt een later."""
        t = self.hass.loop.time() + s
        if self.wacht_tik:
            if self.wacht_tik.when() <= t:
                return
            self.wacht_tik.cancel()
        self.wacht_tik = self.hass.loop.call_at(t, self._tik)

    async def _klok(self, _):
        nu = time.time()
        if nu - self.laatste_tik >= 5 or self.ems.aandrijving.fase == "herstart":
            self._tik()
        if not self.airco_aan():
            self.airco_heel_uur = False
        reden = self.ems.wil_plan(nu)
        if reden and not self.plant:
            await self._plan(nu, reden)
        if int(nu // 60) != self.laatste_minuut:
            self.laatste_minuut = int(nu // 60)
            await self._minuut(nu)

    async def _minuut(self, nu):
        ems, b = self.ems, self.b
        for e in self.b["zon"]:
            self._prijzen_en_zon(e)              # ververst ook de ouderdom als de voorspelling gelijk bleef
        ems.boek.tellers(nu, afname=self._som(b["teller_afname"]), levering=self._som(b["teller_levering"]),
                         opwek=self._som([b["teller_opwek"]]) if "teller_opwek" in b else None)
        stand = {n: self._lees(e, "energie")[0] for n, e in b["toestellen"].items()}
        if "airco_teller" in b:
            stand["airco"] = self._lees(b["airco_teller"], "energie")[0]
        dag = ems.dag_t
        if ems.uurwerk(nu, stand, self.buiten(), self.airco_heel_uur if "airco" in b else None):
            self.airco_heel_uur = self.airco_aan()
            if dag and dag != ems.dag_t:
                await self.kopieer()
        ems.voorraad(nu, self._lees(b["laadstand"], "deel")[0])
        self._controleer(nu)
        if nu - self.laatste_save > 300:
            await self.bewaar()
        async_dispatcher_send(self.hass, SIGNAAL + "_minuut")

    def _controleer(self, nu):
        """Instellingen van de omvormer en eenheden van de bronnen."""
        w, br = self.ems.bewaking, []
        fout = []
        for e, v in self.c["verwachte_instellingen"].items():
            s = self.hass.states.get(e)
            if s is None or s.state in ("unknown", "unavailable"):
                continue
            a, z = getal(s.state), getal(v)
            if (a != z) if a is not None and z is not None else s.state != v:
                fout.append(f"{e} is {s.state}, verwacht {v}")
        br += w.toestand(nu, "omvormerinstelling", bool(fout), "omvormerinstelling wijkt af: " + "; ".join(fout),
                         gevolg="Dit EMS past omvormerinstellingen niet zelf aan.", na_s=120)
        br += w.toestand(nu, "eenheid", bool(self.eenheidfout), "; ".join(self.eenheidfout.values()), na_s=60)
        weg = self.onbereikbaar()
        br += w.toestand(nu, "bediening", bool(weg), "omvormer niet te bedienen: " + ", ".join(weg),
                         gevolg="Laden en ontladen staan stil tot de verbinding terug is.", na_s=60)
        br += w.toestand(nu, "schrijven", self.schakelfout is not None and nu - self.schakelfout[0] < 300,
                         f"opdracht niet aangenomen: {self.schakelfout[1] if self.schakelfout else ''}")
        self._bericht(br)

    async def _plan(self, nu, reden):
        self.plant = True
        try:
            m = self.ems.m or self.metingen()
            soc = self.ems.laadstand()
            if soc is None:
                soc = m["soc"][0]
            if soc is None:
                return
            bms = dict(v=m["bms_v"][0], laad_a=m["bms_laad_a"][0]) if m.get("bms_v") and m["bms_v"][0] else {}
            inv = self.ems.plan_invoer(nu, soc, bms, self.buiten(), self.airco_aan())
            self.ems.plan_nodig = None
            if inv is None:
                self.ems.plan_fout = "geen prijs bekend voor dit kwartier"
                return
            ems, begin = self.ems, time.monotonic()
            p = await asyncio.wait_for(self.hass.async_add_executor_job(reken_plan, ems.i, inv), 60)
            self.rekentijd = dict(plan_s=round(time.monotonic() - begin, 2), reden=reden)
            if ems is self.ems:
                ems.zet_plan(time.time(), p)
                self._tik()
        except Exception as f:                                    # noqa: BLE001  een planfout mag de regeling niet stoppen
            self.ems.plan_fout = repr(f)
            LOG.exception("Thuis EMS: plannen mislukt")
        finally:
            self.plant = False

    @callback
    def _tik(self):
        if not self.loopt:
            return
        nu = time.time()
        if self.wacht_tik:
            self.wacht_tik.cancel()
        self.laatste_tik, self.wacht_tik = nu, None
        ems = self.ems
        conc = self.concurrenten()
        if ems.sturen and conc:
            # precies één regelaar: bij een tweede regeling stopt dit EMS en geeft het de vrijgave terug
            acties, _ = ems.zet_sturen(nu, False)
            ems.afbouw = False                   # één stop; daarna is de andere regeling aan zet
            self._plaats(acties)
            self._bericht(ems.bewaking.meld(nu, "concurrent", "andere regeling actief: " + ", ".join(conc),
                                            actie="Dit EMS is gestopt en geeft geen opdrachten meer.", kritiek=True))
        elif not conc:
            self._bericht(ems.bewaking.klaar(nu, "concurrent"))
        try:
            acties, berichten = ems.tik(nu, self.metingen(), self._schakelstand(), self.blokkade(), self.ingesteld())
        except Exception as f:                                    # noqa: BLE001
            LOG.exception("Thuis EMS: regelstap mislukt")
            acties, berichten = [], ems.bewaking.meld(nu, "programmafout", f"regelstap mislukt: {f!r}", kritiek=True)
            if ems.sturen:
                acties = Aandrijving.UIT
        else:
            berichten += ems.bewaking.klaar(nu, "programmafout")
        self._plaats(acties)
        self._bericht(berichten)
        async_dispatcher_send(self.hass, SIGNAAL)

    def _schakelstand(self):
        """Stand volgens Home Assistant; een eigen, net geschreven stand telt tot de terugmelding vernieuwd is."""
        u = self.schakelaars()
        for r, (v, t) in self.eigen.items():
            if u[r][1] < t:
                u[r] = (v, t)
        return u

    # ================= uitvoeren =================
    def _plaats(self, acties):
        if acties:
            self.rij.put_nowait((time.time(), acties))

    async def _werk(self):
        """Eén schrijver, op volgorde. Een achterhaald vermogen wordt overgeslagen; een stop nooit."""
        while True:
            pakket = [await self.rij.get()]
            while not self.rij.empty():
                pakket.append(self.rij.get_nowait())
            acties = [(t, a) for t, lijst in pakket for a in lijst]
            uit = []
            for n, (t, a) in enumerate(acties):
                if a[0] == "vermogen" and self._achterhaald(a[1], acties[n + 1:]):
                    continue
                if time.time() - t > 20 and a[0] == "schakel" and a[2]:
                    continue                                 # te laat om nog in te schakelen; een stop en het nieuwste vermogen vervallen nooit
                uit.append(a)
            await self._voer(uit)

    @staticmethod
    def _achterhaald(richting, later):
        """Volgt er een nieuwer vermogen voor deze richting voordat de richting wordt ingeschakeld?"""
        for _, x in later:
            if x[1] == richting:
                if x[0] == "vermogen":
                    return True
                if x[2]:
                    return False
        return False

    async def _dienst(self, domein, dienst, entiteit, **data):
        s = self.hass.states.get(entiteit)
        if s is None or s.state == "unavailable":
            # Home Assistant slaat een niet-beschikbare entiteit stil over; dat mag niet als uitgevoerd tellen
            self.schakelfout = (time.time(), f"{domein}.{dienst} {entiteit}: niet beschikbaar")
            return False
        try:
            await asyncio.wait_for(self.hass.services.async_call(domein, dienst, {"entity_id": entiteit, **data}, blocking=True), 8)
            return True
        except Exception as f:                                    # noqa: BLE001  weigering of time-out: melden, niet blind herhalen
            self.schakelfout = (time.time(), f"{domein}.{dienst} {entiteit}: {f!r}")
            LOG.warning("Thuis EMS: %s", self.schakelfout[1])
            return False

    async def _voer(self, acties):
        o, los = self.o, set()           # los = richtingen waarvan het vermogen niet zeker is ingesteld
        for n, (soort, r, v) in enumerate(acties):
            if soort == "vermogen":
                goed = await self._dienst("number", "set_value", o[f"{r}_vermogen"], value=float(v))
                if goed and ("schakel", r, True) in acties[n + 1:]:
                    goed = await self._bevestigd(r, v)       # alleen vóór inschakelen wachten; een stop wacht nergens op
                (los.discard if goed else los.add)(r)
            else:
                if v:
                    # vóór inschakelen. Lukt iets niet, dan blijft de schakelaar uit; de regelstap
                    # merkt dat en probeert het opnieuw. Alleen gepland netladen gaat door zonder bevestigde eindtijden.
                    if self.vak != r:
                        await self._tijdvak(r)
                    fout = "vermogen is niet overgenomen" if r in los else self._bezwaar(r) or \
                        ("eindtijden zijn niet overgenomen" if self.vak != r and not (self.ems.besluit or {}).get("volhouden") else None)
                    if fout:
                        if fout != INGETROKKEN:
                            self.schakelfout = (time.time(), f"{r} niet ingeschakeld: {fout}")
                            LOG.warning("Thuis EMS: %s", self.schakelfout[1])
                        continue
                if await self._dienst("switch", "turn_on" if v else "turn_off", o[f"{r}_schakelaar"]):
                    self.eigen[r] = (v, time.time())
        uit = {a[1] for a in acties if a[0] == "schakel" and not a[2]}
        if len(uit) == 2 and not any(a[0] == "schakel" and a[2] for a in acties) and self.vak:
            await self._tijdvak(None)

    def _bezwaar(self, r):
        """Reden om nu niet in te schakelen: intussen is iets anders besloten of de andere richting staat niet uit."""
        a, s = self.ems.aandrijving, self.hass.states.get(self.o[f"{ONTLADEN if r == LADEN else LADEN}_schakelaar"])
        if not self.ems.sturen or a.fase != "aan" or a.richting != r:
            return INGETROKKEN
        return None if s is not None and s.state == "off" else "andere richting staat niet uit"

    async def _bevestigd(self, r, w):
        """Wacht hoogstens 3 s tot Home Assistant het geschreven vermogen toont."""
        for _ in range(31):
            v = self._lees(self.o[f"{r}_vermogen"], "vermogen")[0]
            if v is not None and abs(v - w) <= self.ems.i.stap_w / 2:
                return True
            await asyncio.sleep(.1)
        self.schakelfout = (time.time(), f"{self.o[f'{r}_vermogen']} staat op {v}, geschreven is {w:.0f} W")
        return False

    async def _tijdvak(self, richting):
        """Eindtijden van de tijdvakken in de omvormer. Of dit nodig is, is niet vastgesteld; zonder eindtijden gebeurt hier niets."""
        goed = True
        for r in (LADEN, ONTLADEN):
            for e in self.o[f"{r}_eindtijden"]:
                goed &= await self._dienst("time", "set_value", e, time="23:59:00" if r == richting else "00:00:00")
        if goed and richting:
            wil = {e: "23:59:00" if r == richting else "00:00:00" for r in (LADEN, ONTLADEN) for e in self.o[f"{r}_eindtijden"]}
            for _ in range(31):              # hoogstens 3 s wachten op de terugmelding
                goed = all((s := self.hass.states.get(e)) and s.state == t for e, t in wil.items())
                if goed:
                    break
                await asyncio.sleep(.1)
        self.vak = richting if goed else "onbekend"      # mislukt: bij de volgende schakelactie opnieuw

    # ================= bediening =================
    async def zet_sturen(self, aan):
        nu = time.time()
        acties, t = self.ems.zet_sturen(nu, aan, self.concurrenten() if aan else ())
        self._plaats(acties)
        if t.startswith("geweigerd"):
            self._bericht(self.ems.bewaking.meld(nu, "vrijgave", "vrijgave " + t, kritiek=True))
        else:
            self._bericht(self.ems.bewaking.klaar(nu, "vrijgave"))
        await self.bewaar()
        async_dispatcher_send(self.hass, SIGNAAL)
        return t

    async def noodstop(self, reden):
        self._plaats(self.ems.noodstop(time.time(), reden))
        self._tik()
        await self.bewaar()

    async def reset(self):
        t = self.ems.reset(time.time(), self.blokkade())
        await self.bewaar()
        return t

    def zet_stand(self, stand):
        if stand == "hand":
            self.hand("rust", 0, self.hand_min)
            return
        self.ems.regelaar.stand, self.ems.regelaar.hand = stand, None
        self.ems.bewaking._log(time.time(), "stand", stand)
        self._tik()

    def hand(self, actie, w, minuten):
        self.ems.regelaar.zet_hand(time.time(), actie, w, minuten * 60)
        self.ems.bewaking._log(time.time(), "stand", f"hand: {actie} {w:.0f} W, {minuten:.0f} min")
        self._tik()

    # ================= melden =================
    def _bericht(self, berichten):
        """Blijvende melding in Home Assistant; een push alleen bij kritiek, hoogstens eens per 30 minuten per soort."""
        nu = time.time()
        for b in berichten:
            pid = "thuis_ems_" + b["code"]
            if b["herstel"]:
                persistent_notification.async_dismiss(self.hass, pid)
            else:
                persistent_notification.async_create(self.hass, b["tekst"], b["titel"] + ("" if self.ems.sturen else " (stuurt niet)"), pid)
            self.hass.bus.async_fire("thuis_ems_melding", dict(code=b["code"], tekst=b["tekst"], herstel=b["herstel"], kritiek=b["kritiek"]))
            dienst = self.c.get("melddienst")
            if dienst and (b["kritiek"] or b["herstel"] and self.push.get(b["code"])) and (b["herstel"] or nu - self.push.get(b["code"], 0) > 1800):
                self.push[b["code"]] = 0 if b["herstel"] else nu
                d, s = dienst.split(".", 1)
                self.hass.async_create_task(self.hass.services.async_call(d, s, {"title": b["titel"], "message": b["tekst"]}, blocking=False))
