"""Proef in een echte Home Assistant-kern met nagebootste entiteiten: instellen, meten, sturen, stoppen en verwijderen.

Uitvoeren: pip install pytest-homeassistant-custom-component, daarna vanuit de hoofdmap: pytest tests_ha
"""
import asyncio
import pathlib
import re
import time
from datetime import timedelta

import pytest
import yaml
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

D = "thuis_ems"
NET = {"net": "sensor.net", "opwek": "sensor.zon", **{f"fase_{s}_{n}": f"sensor.{s}_{n}" for s in ("vermogen", "stroom", "spanning") for n in (1, 2, 3)}}
BATTERIJ = dict(batterij_vermogen="sensor.accu", batterij_ontladen_positief=True, laadstand="sensor.soc", bms_spanning="sensor.bms_v",
                bms_laadstroom="sensor.bms_laad", bms_ontlaadstroom="sensor.bms_ontlaad", temperatuur="sensor.temp")
OMVORMER = dict(laden_schakelaar="switch.laden", ontladen_schakelaar="switch.ontladen", laden_vermogen="number.laden", ontladen_vermogen="number.ontladen",
                laden_eindtijden=["time.laden"], ontladen_eindtijden=["time.ontladen"], concurrenten=["automation.ander"],
                werkmodus="select.modus", werkmodus_verwacht="Self-Use + TOU", externe_noodstop="input_boolean.stop")
PRIJZEN = dict(prijzen="sensor.prijs", zon=["sensor.solcast"], teller_afname=["sensor.teller"])
GRENZEN = dict(capaciteit_kwh=20, max_w=9000, fase_a=25, soc_min=10, soc_max=95, rendement=92, slijtage=.02, herstel_laden=True, saldering_overschot=False)
STAPPEN = (("net", NET), ("batterij", BATTERIJ), ("omvormer", OMVORMER), ("prijzen", PRIJZEN), ("grenzen", GRENZEN))
ALLES = {k: v for _, d in STAPPEN for k, v in d.items()}


def zet(hass, net=1500, soc=60, accu=0, zon=0):
    for e, v, eenheid in (("net", net, "W"), ("zon", zon, "W"), ("accu", accu, "W"), ("soc", soc, "%"), ("bms_v", 410, "V"), ("bms_laad", 50, "A"),
                          ("bms_ontlaad", 50, "A"), ("temp", 22, "°C"), ("teller", 1000, "kWh"),
                          *((f"vermogen_{n}", round(net / 3), "W") for n in (1, 2, 3)), *((f"stroom_{n}", int(abs(net) / 690), "A") for n in (1, 2, 3)),
                          *((f"spanning_{n}", 230, "V") for n in (1, 2, 3))):
        hass.states.async_set("sensor." + e, str(v), {"unit_of_measurement": eenheid}, force_update=True)


def diensten(hass, log):
    """Nagebootste omvormer: legt elke opdracht vast en meldt de nieuwe stand direct terug. Het laden van het EMS registreert
    de diensten van Home Assistant zelf; daarom moeten deze daarna opnieuw worden gezet."""
    def dienst(domein, naam, waarde):
        async def f(call):
            e = call.data["entity_id"]
            e = e[0] if isinstance(e, list) else e
            v = waarde(call)
            log.append((e, v))
            hass.states.async_set(e, v, hass.states.get(e).attributes, force_update=True)
        hass.services.async_register(domein, naam, f)
    dienst("switch", "turn_on", lambda c: "on")
    dienst("switch", "turn_off", lambda c: "off")
    dienst("number", "set_value", lambda c: str(c.data["value"]))
    dienst("time", "set_value", lambda c: str(c.data["time"]))


@pytest.fixture
def klok(monkeypatch):
    """time.time() met een verschuiving die elke regelstap groter wordt; wachten binnen asyncio loopt gewoon door."""
    echt, vooruit = time.time, [0.0]
    monkeypatch.setattr(time, "time", lambda: echt() + vooruit[0])
    return vooruit


@pytest.fixture
def huis(hass, klok):
    """Entiteiten zoals een omvormerintegratie ze zou geven. Geeft de lijst van opdrachten terug."""
    hass.data["proefklok"] = klok
    zet(hass)
    nu = dt_util.now()
    begin = nu.replace(minute=nu.minute // 15 * 15, second=0, microsecond=0)
    hass.states.async_set("sensor.prijs", "0.40", {"unit_of_measurement": "€/kWh", "forecast": [dict(
        start_date=begin + timedelta(minutes=15 * n), end_date=begin + timedelta(minutes=15 * n + 15), price_tax_included=dict(amount=4000000),
        price_tax_excluded=dict(amount=2700000), epex_price=.2, return_price=.2, return_price_base=.2) for n in range(60)]})
    half = nu.replace(minute=0, second=0, microsecond=0)
    hass.states.async_set("sensor.solcast", "0", {"unit_of_measurement": "kWh", "detailedForecast": [
        dict(period_start=half + timedelta(minutes=30 * n), pv_estimate=0, pv_estimate10=0, pv_estimate90=0) for n in range(48)]})
    for e, v in (("switch.laden", "off"), ("switch.ontladen", "off"), ("number.laden", "0"), ("number.ontladen", "0"), ("time.laden", "00:00:00"),
                 ("time.ontladen", "00:00:00"), ("automation.ander", "off"), ("select.modus", "Self-Use + TOU"), ("input_boolean.stop", "off")):
        hass.states.async_set(e, v, {"unit_of_measurement": "W"} if e.startswith("number") else {})
    log = hass.data["proeflog"] = []
    diensten(hass, log)
    return log


async def laad(hass):
    entry = MockConfigEntry(domain=D, data=ALLES, title="Thuis EMS")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diensten(hass, hass.data["proeflog"])
    return entry


async def stap(hass, entry, n=1, **m):
    """Nieuwe metingen en de regelstappen die daarbij horen, telkens 5 seconden later."""
    k = entry.runtime_data
    for _ in range(n):
        hass.data["proefklok"][0] += 5
        zet(hass, **m)
        for e in ("switch.laden", "switch.ontladen", "number.laden", "number.ontladen"):      # terugmelding van de omvormer
            s = hass.states.get(e)
            hass.states.async_set(e, s.state, s.attributes, force_update=True)
        await k._klok(None)
        k._tik()
        await hass.async_block_till_done()
        for _ in range(100):
            if k.rij.empty():
                break
            await asyncio.sleep(.02)
        await asyncio.sleep(.05)


async def doorloop(hass, r, stappen=STAPPEN):
    for naam, d in stappen:
        assert (r["type"], r["step_id"], r["errors"]) == ("form", naam, {}), r
        r = await hass.config_entries.flow.async_configure(r["flow_id"], d)
    return r


async def test_instellen_en_standaard_niet_sturen(hass, huis):
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await doorloop(hass, r)
    await hass.async_block_till_done()
    assert r["type"] == "create_entry" and r["data"] == ALLES
    entry = r["result"]
    diensten(hass, huis)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("switch.thuis_ems_sturen").state == "off"
    await stap(hass, entry, 30)
    assert huis == [], "zonder vrijgave mag er geen enkele opdracht gaan"
    assert hass.states.get("sensor.thuis_ems_plan").state not in ("unknown", "unavailable")
    assert hass.states.get("sensor.thuis_ems_net").state == "1500"
    tweede = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    assert tweede["type"] == "abort"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert huis == []


async def test_verkeerde_keuzes_worden_geweigerd(hass, huis):
    hass.states.async_set("sensor.fout", "3", {"unit_of_measurement": "kWh"})
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], NET | {"net": "sensor.fout"})
    assert r["errors"] == {"net": "eenheid"} and "sensor.fout" in r["description_placeholders"]["detail"]
    r = await hass.config_entries.flow.async_configure(r["flow_id"], NET | {"opwek": "sensor.net"})
    assert r["errors"] == {"opwek": "dubbel"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], NET)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], BATTERIJ)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], OMVORMER | {"ontladen_schakelaar": "switch.laden"})
    assert r["errors"] == {"ontladen_schakelaar": "dubbel"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {k: v for k, v in OMVORMER.items() if k != "werkmodus_verwacht"})
    assert r["errors"] == {"werkmodus_verwacht": "werkmodus"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], OMVORMER)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], PRIJZEN | {"prijzen": "sensor.net"})
    assert r["errors"] == {"prijzen": "attribuut"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], PRIJZEN)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], GRENZEN | {"melddienst": "telefoon"})
    assert r["errors"] == {"melddienst": "dienst"}
    with pytest.raises(Exception):
        await hass.config_entries.flow.async_configure(r["flow_id"], GRENZEN | {"max_w": 12000})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], GRENZEN)
    assert r["type"] == "create_entry"


async def test_sturen_stoppen_en_herladen(hass, huis):
    entry = await laad(hass)
    k = entry.runtime_data
    await stap(hass, entry, 2)
    await k.zet_sturen(True)
    await stap(hass, entry, 4)
    assert ("switch.ontladen", "on") in huis, (k.ems.besluit, huis)
    vermogen = [float(v) for e, v in huis if e == "number.ontladen"][-1]
    assert 1000 < vermogen <= 1600                                    # volgt het huistekort van 1.500 W
    assert hass.states.get("switch.laden").state == "off"
    assert huis.index(("number.ontladen", str(vermogen))) < huis.index(("switch.ontladen", "on"))
    # andere regeling aan: stoppen en vrijgave terug
    hass.states.async_set("automation.ander", "on")
    await stap(hass, entry)
    assert k.ems.sturen is False and hass.states.get("switch.ontladen").state == "off"
    assert (await k.zet_sturen(True)).startswith("geweigerd")
    hass.states.async_set("automation.ander", "off")
    await k.zet_sturen(True)
    await stap(hass, entry, 4)
    assert hass.states.get("switch.ontladen").state == "on"
    # herladen: eerst beide richtingen uit, daarna hervatten
    huis.clear()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get("switch.ontladen").state == "off" and float(hass.states.get("number.ontladen").state) == 0
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.ems.sturen is True
    await hass.config_entries.async_unload(entry.entry_id)


async def test_noodstop_en_diensten(hass, huis):
    entry = await laad(hass)
    k = entry.runtime_data
    await k.zet_sturen(True)
    await stap(hass, entry, 4)
    assert hass.states.get("switch.ontladen").state == "on"
    await hass.services.async_call(D, "noodstop", {"reden": "proef"}, blocking=True)
    await stap(hass, entry, 2)
    assert hass.states.get("switch.ontladen").state == "off"
    assert hass.states.get("binary_sensor.thuis_ems_noodstop_actief").state == "on"
    hass.states.async_set("input_boolean.stop", "on")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(D, "reset_noodstop", blocking=True)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(D, "herstel_kopie", {"bestand": "../secrets.yaml"}, blocking=True)
    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(D, "hand", {"actie": "rust", "minuten": 5}, blocking=True)


async def test_opnieuw_instellen_zet_sturen_uit(hass, huis):
    entry = await laad(hass)
    await entry.runtime_data.zet_sturen(True)
    await stap(hass, entry, 4)
    r = await hass.config_entries.flow.async_init(D, context={"source": "reconfigure", "entry_id": entry.entry_id})
    zonder = {k: v for k, v in OMVORMER.items() if k not in ("externe_noodstop", "concurrenten")}
    r = await doorloop(hass, r, [(n, zonder if n == "omvormer" else d | {"max_w": 5000} if n == "grenzen" else d) for n, d in STAPPEN])
    await hass.async_block_till_done()
    assert (r["type"], r["reason"]) == ("abort", "reconfigure_successful")
    assert "externe_noodstop" not in entry.data and entry.data["max_w"] == 5000
    k = entry.runtime_data
    assert k.ems.i.max_w == 5000 and k.ems.sturen is False
    assert hass.states.get("switch.ontladen").state == "off" and hass.states.get("switch.thuis_ems_sturen").state == "off"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_verwijderen_ruimt_opslag_op(hass, huis, hass_storage):
    entry = await laad(hass)
    await stap(hass, entry)
    await entry.runtime_data.bewaar(True)
    assert "thuis_ems" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "thuis_ems" not in hass_storage and "thuis_ems_boekhouding" not in hass_storage


def teksten(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from teksten(v)
    elif isinstance(x, list):
        for v in x:
            yield from teksten(v)
    elif isinstance(x, str):
        yield x


async def test_dashboard(hass, huis):
    """Elke entiteit in het dashboard bestaat en elke tekstkaart is te berekenen, met en zonder geladen EMS."""
    bestand = pathlib.Path(__file__).parent.parent / "dashboard" / "thuis_ems_dashboard.yaml"
    board = yaml.safe_load(bestand.read_text(encoding="utf-8"))
    kaarten = [t for t in teksten(board) if "{{" in t or "{%" in t]
    assert kaarten
    for t in kaarten:
        Template(t, hass).async_render(parse_result=False)
    entry = await laad(hass)
    await stap(hass, entry, 3)
    k = entry.runtime_data
    await k._minuut(time.time())
    await hass.async_block_till_done()
    gebruikt = set(re.findall(r"\b(?:sensor|binary_sensor|switch|select|button|number)\.[a-z0-9_]+", "\n".join(teksten(board))))
    assert gebruikt and all("thuis_ems_" in e for e in gebruikt), [e for e in gebruikt if "thuis_ems_" not in e]
    assert not [e for e in gebruikt if hass.states.get(e) is None]
    for t in kaarten:
        uit = Template(t, hass).async_render(parse_result=False)
        assert "EMS is niet geladen" not in uit and "None" not in uit, uit
    await hass.config_entries.async_unload(entry.entry_id)
