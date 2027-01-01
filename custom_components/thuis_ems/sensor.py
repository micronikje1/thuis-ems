"""Sensoren: verwachting, opdracht, meting en berekening staan apart (doel 20, 21)."""
import time

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass

from .basis_entiteit import Basis
from .kern import VERSIE
from .kern.basis import lokaal


def _tijd(t):
    return None if t is None else lokaal(t).isoformat(timespec="minutes")


def _rond(d, n=3):
    return {a: round(b, n) if isinstance(b, float) else b for a, b in d.items()}


class S(Basis, SensorEntity):
    platform_naam = "sensor"

    def __init__(self, k, sleutel, naam, icoon, waarde, attrs=None, eenheid=None, klasse=None, minuut=False):
        super().__init__(k, sleutel, naam, icoon)
        self.waarde, self.attrs, self.minuut = waarde, attrs, minuut
        self._attr_native_unit_of_measurement = eenheid
        self._attr_device_class = klasse
        if eenheid in ("W", "%", "A", "°C"):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        try:
            v = self.waarde(self.k)
        except (KeyError, TypeError, AttributeError, IndexError):
            return None
        return v[:255] if isinstance(v, str) else v

    @property
    def extra_state_attributes(self):
        try:
            return self.attrs(self.k) if self.attrs else None
        except (KeyError, TypeError, AttributeError, IndexError):
            return None


class Zwaar(S):
    """Grote attributen gaan niet naar de recorder."""
    _unrecorded_attributes = frozenset({"verloop", "uitleg_verloop", "netladen_later", "logboek", "rekentijd", "dekking",
                                        "metingen", "rijen"})


class Snel(S):
    """Verandert elke paar seconden: alleen reden, niveau, stand, beperking, reserve en laaddoel gaan naar de recorder."""
    _unrecorded_attributes = frozenset({
        "gevraagd_w", "toegestaan_w", "opdracht_w", "ingesteld_w", "gemeten_batterij_w", "gemeten_net_w", "zon_w", "net_w", "overschot_w",
        "max_laden_w", "max_ontladen_w", "grens_laden", "grens_ontladen", "wachttijd_s", "uitvoering", "laadstand", "meetfouten"})


def _heel(v):
    return None if v is None else round(v)


def besluit(k):
    b = k.ems.besluit
    return None if b is None else (b["richting"] or "rust")


def besluit_attrs(k):
    e, b = k.ems, k.ems.besluit
    if b is None:
        return None
    m = e.m or {}
    r = e.regelaar
    return dict(reden=b["reden"], niveau=b["niveau"], bedrijfsstand=r.stand,
                actieve_regelaar="Thuis EMS" if e.sturen else ", ".join(k.concurrenten()) or "geen; Thuis EMS stuurt niet en rekent alleen mee",
                gevraagd_w=b["gevraagd_w"], toegestaan_w=b["toegestaan_w"], opdracht_w=b["w"],
                ingesteld_w=e.aandrijving.status()["ingesteld_w"] if e.sturen else None,
                gemeten_batterij_w=m["accu"][0] if m.get("accu") else None, gemeten_net_w=m["p1"][0] if m.get("p1") else None,
                denkbeeldige_batterij=not e.sturen, laadstand=e.laadstand(),
                zon_w=b["zon_w"], net_w=b["net_w"], overschot_w=b.get("overschot_w"), beperking=b.get("beperking"),
                grens_laden=b.get("grens_laden"), max_laden_w=b.get("max_laden_w"), grens_ontladen=b.get("grens_ontladen"),
                max_ontladen_w=b.get("max_ontladen_w"), reserve=b.get("reserve"), laaddoel=b.get("laaddoel"), planbron=b.get("planbron"),
                prijsblokkade=b.get("prijsblokkade"), wachttijd_s=b.get("wacht_s"), meetfouten=b.get("fout") or {},
                uitvoering=e.aandrijving.status() if e.sturen else None,
                handbediening=dict(r.hand, tot=_tijd(r.hand["tot"])) if r.hand else None)


def plan_attrs(k):
    p = k.ems.plan
    if not p:
        return dict(fout=k.ems.plan_fout)
    t = p["tekort"]
    return dict(berekend=_tijd(p["t"]), reserve=p["reserve"], laaddoel=p["doel"], netladen=p["netladen"], netladen_kwh=p["net_kwh"],
                zon_meting=p["zon_meting"], planperiode=[_tijd(p["q0"]), _tijd(p["einde"])], kwartieren_met_prijs=p["kwartieren"] - p["geschat"] - len(p["gaten"]),
                kwartieren_geschat=p["geschat"], ontbrekende_kwartieren=[_tijd(x) for x in p["gaten"]],
                prijsversie=p["prijsversie"], laatste_prijsverwerking=_tijd(k.ems.prijs_t), kosten_verwacht=p["kosten"],
                verschil_met_niet_netladen=round(p["kosten"]["zonder_netladen"] - p["kosten"]["met_netladen"], 3),
                dekking=dict(t, tot=_tijd(t["tot"]), van=_tijd(t["van"]), eind=_tijd(t["eind"])), rekentijd=k.rekentijd,
                netladen_later=[[_tijd(x["t"]), x["kwh"]] for x in p["net_later"]],
                uitleg_verloop="tijd, netladen W, zonladen W, ontladen W, laadstand %, afnameprijs, geschat, verwacht verbruik W, verwachte zon W", verloop=p["verloop"],
                fout=k.ems.plan_fout)


def prijs_attrs(k):
    e, nu = k.ems, time.time()
    t = e.prijzen.tarief(int(nu // 900 * 900), e.i.saldering_overschot)
    j = lokaal(nu).year
    s = e.boek.leverstand(j)
    return dict(t or {}, model="2026 met saldering" if j < 2027 else "vanaf 2027 zonder saldering",
                teruggeleverd_dit_jaar_kwh=None if s is None else round(s, 1), bonusgrens_kwh=e.i.bonus_kwh,
                status="Prijs onbekend - huisondersteuning als terugval" if not t or t["bron"] == "schatting" else "bekend")


def prijs(k):
    t = k.ems.prijzen.tarief(int(time.time() // 900 * 900))
    return None if not t or t["bron"] == "schatting" else round(t["vol"], 5)


def prognose_attrs(k):
    e = k.ems
    return dict(huisverbruik=e.verbruik.foutmaat(), uren_met_voldoende_waarnemingen=e.verbruik.geleerd(), niveaucorrectie=round(e.verbruik.niveau(), 3),
                afgekeurde_uren=e.verbruik.afgekeurd, zon=e.zon.status(time.time()))


def meetfouten(k):
    nu = time.time()
    return sum(w is None or not -5 <= nu - t <= grens for _, _, _, w, _, t, grens in k.metinglijst())


def diagnose_attrs(k):
    nu, i, o = time.time(), k.ems.i, k.o
    toon = lambda e: s.state if (s := k.hass.states.get(e)) else "ontbreekt"
    return dict(metingen=[[naam, e, w, eenheid, round(nu - t) if t else None, grens, w is not None and -5 <= nu - t <= grens]
                          for _, naam, e, w, eenheid, t, grens in k.metinglijst()],
                omvormer={n: toon(o[n]) for n in ("laden_schakelaar", "ontladen_schakelaar", "laden_vermogen", "ontladen_vermogen")},
                niet_te_bedienen=k.onbereikbaar(), verkeerde_eenheid=list(k.eenheidfout.values()), versie=VERSIE,
                grenzen=dict(soc_min=i.soc_min, ontladen_tot=i.bodem, soc_max=i.soc_max, max_w=i.max_w, fase_a=i.fase_a,
                             fase_werkgrens_a=round(i.fase_a * i.fase_deel, 2), capaciteit_kwh=i.capaciteit_kwh, rendement=i.rendement,
                             slijtage=i.slijtage, bijladen=i.herstel_laden, bijladen_w=i.herstel_w, omzet_laden=i.omzet_laden,
                             omzet_ontladen=i.omzet_ontladen))


def dag(k, plus=0):
    return k.ems.boek.dagrapport(time.time(), plus)


def maand(k):
    return k.ems.boek.maandrapport(time.time())


async def async_setup_entry(hass, entry, add):
    k = entry.runtime_data
    add([
        Snel(k, "besluit", "besluit", "mdi:battery-sync", besluit, besluit_attrs),
        S(k, "opdracht", "opdracht vermogen", "mdi:flash", lambda k: {"laden": 1, "ontladen": -1}.get(k.ems.besluit["richting"], 0) * k.ems.besluit["w"],
          lambda k: dict(teken="+ is laden, - is ontladen; W DC"), "W", SensorDeviceClass.POWER),
        Zwaar(k, "plan", "plan", "mdi:chart-timeline-variant", lambda k: k.ems.plan["reden"], plan_attrs),
        S(k, "reserve", "reserve", "mdi:battery-lock", lambda k: k.ems.plan["reserve"], None, "%"),
        S(k, "huisverbruik", "huisverbruik", "mdi:home-lightning-bolt", lambda k: None if k.ems.huis is None else round(k.ems.huis),
          lambda k: dict(soort="berekening uit metingen: netmeter + zon + batterij, W AC"), "W", SensorDeviceClass.POWER),
        S(k, "net", "netvermogen", "mdi:transmission-tower", lambda k: _heel(k.waarde("p1")), lambda k: dict(teken="+ is afname, - is teruglevering"),
          "W", SensorDeviceClass.POWER),
        S(k, "zon", "zonvermogen", "mdi:solar-power", lambda k: _heel(k.waarde("pv")), None, "W", SensorDeviceClass.POWER),
        S(k, "batterij", "batterijvermogen", "mdi:battery-charging", lambda k: _heel(k.waarde("accu")),
          lambda k: dict(teken="+ is laden, - is ontladen; W DC"), "W", SensorDeviceClass.POWER),
        S(k, "laadstand", "laadstand", None, lambda k: k.waarde("soc"), None, "%", SensorDeviceClass.BATTERY),
        S(k, "temperatuur", "temperatuur omvormer", "mdi:thermometer", lambda k: k.waarde("temp"), None, "°C", SensorDeviceClass.TEMPERATURE),
        *(S(k, f"stroom_fase_{n}", f"stroom fase {n}", "mdi:current-ac", lambda k, n=n: k.waarde(f"stroom{n}"), None, "A", SensorDeviceClass.CURRENT)
          for n in (1, 2, 3)),
        Zwaar(k, "diagnose", "metingen te oud of ongeldig", "mdi:stethoscope", meetfouten, diagnose_attrs, minuut=True),
        Zwaar(k, "kwartieren", "gemeten kwartieren", "mdi:table-clock", lambda k: len(k.kwartieren()),
              lambda k: dict(uitleg="begin, netafname, teruglevering, zon, huis, geladen, ontladen (kWh), afnameprijs, gemeten deel",
                             rijen=k.kwartieren()), minuut=True),
        S(k, "prijs", "afnameprijs", "mdi:currency-eur", prijs, prijs_attrs, "EUR/kWh"),
        S(k, "prognose", "prognose", "mdi:weather-partly-cloudy", lambda k: k.ems.verbruik.foutmaat()["status"], prognose_attrs, minuut=True),
        S(k, "rekening_vandaag", "energierekening vandaag", "mdi:receipt-text", lambda k: round(dag(k)["rekening"], 3),
          lambda k: dict(soort="berekening uit metingen", **_rond(dag(k)), gisteren=_rond(dag(k, -1))), "EUR", SensorDeviceClass.MONETARY, True),
        S(k, "besparing_vandaag", "berekende besparing vandaag", "mdi:piggy-bank", lambda k: round(dag(k)["besparing"], 3),
          lambda k: dict(soort="berekening: zelfde woning zonder batterij min energierekening"), "EUR", SensorDeviceClass.MONETARY, True),
        S(k, "maand", "minimumeis per maand", "mdi:calendar-check", lambda k: maand(k)["eis"],
          lambda k: dict(uitleg="kosten met batterij, incl. slijtage en gecorrigeerd voor de voorraad, lager dan zonder batterij", **_rond(maand(k)),
                         afgesloten_maanden=k.ems.boek.maanden,
                         besparing_sinds_start=round(k.ems.boek.totaal_besparing(), 2)), minuut=True),
        S(k, "schaduwvergelijking", "schaduwvergelijking", "mdi:scale-balance", lambda k: k.ems.vergelijking(time.time())["status"],
          lambda k: dict(uitleg="bedragen in euro; verschil positief = dit EMS zou goedkoper zijn; berekening zonder uitvoeringsstoringen",
                         **k.ems.vergelijking(time.time())), minuut=True),
        Zwaar(k, "meldingen", "meldingen", "mdi:alert-circle-outline", lambda k: k.ems.bewaking.status()["aantal"],
              lambda k: dict(k.ems.bewaking.status(), logboek=[[_tijd(a), b, c] for a, b, c in k.ems.bewaking.log[-60:]]), minuut=True),
    ])
