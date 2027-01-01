"""Instellen via Instellingen > Apparaten en diensten. Elke stap controleert eenheden en attributen van de gekozen entiteiten."""
import voluptuous as vol

from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState, ConfigFlow
from homeassistant.helpers.selector import (
    BooleanSelector, EntitySelector, EntitySelectorConfig, NumberSelector, NumberSelectorConfig, NumberSelectorMode, TextSelector)

from .const import BATTERIJ, DOMAIN, LIJSTEN, NET, TELLERS, instellingen
from .kern.instellingen import Instellingen
from .koppeling import SOORT

LEEG = ("unknown", "unavailable")


def _e(*domein, meer=False):
    return EntitySelector(EntitySelectorConfig(domain=list(domein), multiple=meer))


def _g(laag, hoog, stap, eenheid=None):
    c = dict(min=laag, max=hoog, step=stap, mode=NumberSelectorMode.BOX)
    return NumberSelector(NumberSelectorConfig(**c, unit_of_measurement=eenheid) if eenheid else NumberSelectorConfig(**c))


S = ("sensor",)
# stap -> [(veld, verplicht, selector, standaardwaarde)]
STAPPEN = {
    "net": [(v, True, _e(*S), None) for v in NET],
    "batterij": [("batterij_vermogen", True, _e(*S), None), ("batterij_ontladen_positief", True, BooleanSelector(), True),
                 *((v, True, _e(*S), None) for v in BATTERIJ if v != "batterij_vermogen")],
    "omvormer": [("laden_schakelaar", True, _e("switch"), None), ("ontladen_schakelaar", True, _e("switch"), None),
                 ("laden_vermogen", True, _e("number"), None), ("ontladen_vermogen", True, _e("number"), None),
                 ("laden_eindtijden", False, _e("time", meer=True), None), ("ontladen_eindtijden", False, _e("time", meer=True), None),
                 ("werkmodus", False, _e("select"), None), ("werkmodus_verwacht", False, TextSelector(), None),
                 ("concurrenten", False, _e("automation", "switch", "input_boolean", meer=True), None),
                 ("externe_noodstop", False, _e("input_boolean", "binary_sensor", "switch"), None)],
    "prijzen": [("prijzen", True, _e(*S), None), ("marktprijzen", False, _e(*S), None), ("zon", False, _e(*S, meer=True), None),
                ("teller_afname", False, _e(*S, meer=True), None), ("teller_levering", False, _e(*S, meer=True), None),
                ("teller_opwek", False, _e(*S), None), ("buitentemperatuur", False, _e(*S, meer=True), None),
                ("airco", False, _e("climate"), None), ("airco_teller", False, _e(*S), None), ("toestellen", False, _e(*S, meer=True), None)],
    "grenzen": [("capaciteit_kwh", True, _g(1, 100, .1, "kWh"), 20), ("max_w", True, _g(500, 9000, 10, "W"), 9000),
                ("fase_a", True, _g(6, 25, 1, "A"), 25), ("soc_min", True, _g(10, 50, 1, "%"), 10), ("soc_max", True, _g(50, 95, 1, "%"), 95),
                ("rendement", True, _g(50, 100, 1, "%"), 92), ("slijtage", True, _g(0, 1, .001, "€/kWh"), .02),
                ("herstel_laden", True, BooleanSelector(), True), ("saldering_overschot", True, BooleanSelector(), False),
                ("teruggeleverd_dit_jaar_kwh", False, _g(0, 100000, .1, "kWh"), None), ("melddienst", False, TextSelector(), None)],
}
VOLGORDE = list(STAPPEN)


class ThuisEmsFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self.d = {}

    async def async_step_user(self, user_input=None):
        return await self.async_step_net()

    async def async_step_reconfigure(self, user_input=None):
        """Alle stappen opnieuw, met de huidige keuzes ingevuld. Daarna staat sturen uit."""
        self.d = dict(self._get_reconfigure_entry().data)
        return await self.async_step_net()

    async def async_step_net(self, user_input=None):
        return await self._stap("net", user_input)

    async def async_step_batterij(self, user_input=None):
        return await self._stap("batterij", user_input)

    async def async_step_omvormer(self, user_input=None):
        return await self._stap("omvormer", user_input)

    async def async_step_prijzen(self, user_input=None):
        return await self._stap("prijzen", user_input)

    async def async_step_grenzen(self, user_input=None):
        return await self._stap("grenzen", user_input)

    async def _stap(self, naam, invoer):
        velden, fout, uitleg = STAPPEN[naam], {}, {"detail": ""}
        if invoer is not None:
            fout, uitleg["detail"] = self._keur(naam, invoer)
            if not fout:
                # een leeggemaakt veld ontbreekt in de invoer en moet dan ook uit de opgeslagen keuzes verdwijnen
                self.d = {k: v for k, v in self.d.items() if k not in {v[0] for v in velden}} | invoer
                n = VOLGORDE.index(naam) + 1
                if n < len(VOLGORDE):
                    return await self._stap(VOLGORDE[n], None)
                return await self._klaar()
        nu = self.d if invoer is None else invoer
        schema = {}
        for veld, verplicht, keuze, std in velden:
            x = nu.get(veld, std if invoer is None and veld not in self.d else None)
            soort = vol.Required if verplicht else vol.Optional
            schema[soort(veld, description={"suggested_value": x}) if x is not None else soort(veld)] = keuze
        return self.async_show_form(step_id=naam, data_schema=vol.Schema(schema), errors=fout, description_placeholders=uitleg,
                                    last_step=naam == VOLGORDE[-1])

    async def _klaar(self):
        if self.source != SOURCE_RECONFIGURE:
            return self.async_create_entry(title="Thuis EMS", data=self.d)
        entry = self._get_reconfigure_entry()
        if entry.state is ConfigEntryState.LOADED:
            await entry.runtime_data.stop(vrijgave=False)      # stop met de oude entiteiten, voordat de nieuwe gaan gelden
        return self.async_update_reload_and_abort(entry, data=self.d)

    def _keur(self, naam, d):
        """Geeft ({veld: foutcode}, uitleg). Een entiteit die nu geen waarde geeft, wordt niet afgekeurd."""
        fout, detail = {}, []
        for veld, soort in {**NET, **BATTERIJ, **TELLERS, "laden_vermogen": "vermogen", "ontladen_vermogen": "vermogen"}.items():
            for e in self._lijst(d, veld):
                s = self.hass.states.get(e)
                eenheid = s.attributes.get("unit_of_measurement") if s else None
                if s and s.state not in LEEG and SOORT.get(eenheid) != soort:
                    fout[veld] = "eenheid"
                    detail.append(f"{e}: {eenheid or 'geen eenheid'}, nodig is {soort}")
        for veld, attribuut in LIJSTEN.items():
            for e in self._lijst(d, veld):
                s = self.hass.states.get(e)
                if s and s.state != "unavailable" and not isinstance(s.attributes.get(attribuut), (list, tuple)):
                    fout[veld] = "attribuut"
                    detail.append(f"{e}: attribuut {attribuut} ontbreekt")
        enkel = [(v, d[v]) for v, *_ in STAPPEN[naam] if isinstance(d.get(v), str) and v not in ("werkmodus_verwacht", "melddienst")]
        for n, (veld, e) in enumerate(enkel):
            if e in [x for _, x in enkel[:n]]:
                fout[veld] = "dubbel"
        if bool(d.get("werkmodus")) != bool(d.get("werkmodus_verwacht")):
            fout["werkmodus_verwacht"] = "werkmodus"
        if d.get("melddienst") and (d["melddienst"].count(".") != 1 or not all(d["melddienst"].split("."))):
            fout["melddienst"] = "dienst"
        if naam == "grenzen" and not fout:
            try:
                Instellingen(**instellingen(d))
            except ValueError as f:
                fout["base"] = "grenzen"
                detail.append(str(f))
        return fout, "; ".join(detail)

    @staticmethod
    def _lijst(d, veld):
        x = d.get(veld)
        return [] if not x else [x] if isinstance(x, str) else x
