"""Thuis EMS: koppeling van de kern met Home Assistant.

Na installatie rekent het EMS alleen mee. Er gaat pas een opdracht naar de omvormer als de schakelaar 'Thuis EMS sturen' aan staat.
"""
import voluptuous as vol

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store

from .const import DOMAIN, PLATFORMEN, naar_conf
from .koppeling import Koppeling

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass, config):
    """Registreert de diensten. De instellingen zelf lopen via Instellingen > Apparaten en diensten."""

    def k():
        geladen = hass.config_entries.async_loaded_entries(DOMAIN)
        if not geladen:
            raise ServiceValidationError("Thuis EMS is niet geladen")
        return geladen[0].runtime_data

    async def noodstop(call):
        await k().noodstop(call.data.get("reden", "opdracht gebruiker"))

    async def reset(call):
        t = await k().reset()
        if t != "opgeheven":
            raise ServiceValidationError("Noodstop: " + t)

    async def hand(call):
        try:
            k().hand(call.data["actie"], call.data["vermogen"], call.data["minuten"])
        except ValueError as f:
            raise ServiceValidationError(str(f)) from f

    async def herstel(call):
        try:
            await k().herstel(call.data["bestand"])
        except (OSError, ValueError) as f:
            raise ServiceValidationError(str(f)) from f

    async def bewaar(call):
        await k().kopieer()

    hass.services.async_register(DOMAIN, "noodstop", noodstop, vol.Schema({vol.Optional("reden"): cv.string}))
    async_register_admin_service(hass, DOMAIN, "reset_noodstop", reset)
    async_register_admin_service(hass, DOMAIN, "hand", hand, vol.Schema({
        vol.Required("actie"): vol.In(["laden", "ontladen", "rust"]),
        vol.Optional("vermogen", default=0): vol.All(vol.Coerce(float), vol.Range(0, 9000)),
        vol.Required("minuten"): vol.All(vol.Coerce(float), vol.Range(1, 240))}))
    async_register_admin_service(hass, DOMAIN, "maak_kopie", bewaar)
    async_register_admin_service(hass, DOMAIN, "herstel_kopie", herstel, vol.Schema({vol.Required("bestand"): cv.string}))
    return True


async def async_setup_entry(hass, entry):
    """Zet de koppeling op. Een fout in de instellingen houdt het EMS tegen in plaats van iets te raden."""
    k = entry.runtime_data = Koppeling(hass, naar_conf(entry.data))
    await k.laad()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMEN)

    async def begin(_):
        await k.start()

    entry.async_on_unload(async_at_started(hass, begin))
    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, k.stop))
    return True


async def async_unload_entry(hass, entry):
    """Eerst beide richtingen uit, daarna pas de entiteiten weg."""
    await entry.runtime_data.stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMEN)


async def async_remove_entry(hass, entry):
    """Verwijdert leerdata en boekhouding. Kopieën in de map thuis_ems_kopie blijven staan."""
    for naam in ("thuis_ems", "thuis_ems_boekhouding"):
        await Store(hass, 1, naam).async_remove()
