from homeassistant.components.select import SelectEntity

from .basis_entiteit import Basis
from .kern.regelaar import STANDEN


class Stand(Basis, SelectEntity):
    """automatisch; hand (tijdelijk, met eindtijd); uit (alleen overschot laden); vrijgegeven (geen enkele opdracht)."""
    platform_naam = "select"
    _attr_options = list(STANDEN)

    @property
    def current_option(self):
        return self.k.ems.regelaar.stand

    async def async_select_option(self, option):
        self.k.zet_stand(option)
        self.async_write_ha_state()


async def async_setup_entry(hass, entry, add):
    add([Stand(entry.runtime_data, "bedrijfsstand", "bedrijfsstand", "mdi:cog-play")])
