"""Gemeenschappelijke basis van de entiteiten."""
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .kern import VERSIE
from .koppeling import SIGNAAL


class Basis(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = False
    _attr_device_info = DeviceInfo(identifiers={(DOMAIN, DOMAIN)}, name="Thuis EMS", entry_type=DeviceEntryType.SERVICE, sw_version=VERSIE)
    minuut = False

    def __init__(self, k, sleutel, naam, icoon):
        self.k = k
        self._attr_unique_id = "thuis_ems_" + sleutel
        self._attr_name = "Thuis EMS " + naam
        self._attr_icon = icoon
        self.entity_id = f"{self.platform_naam}.thuis_ems_{sleutel}"

    async def async_added_to_hass(self):
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAAL + ("_minuut" if self.minuut else ""), self.async_write_ha_state))
