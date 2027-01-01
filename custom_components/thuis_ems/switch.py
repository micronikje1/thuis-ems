from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import ServiceValidationError

from .basis_entiteit import Basis


class Sturen(Basis, SwitchEntity):
    """Vrijgave. Uit = dit EMS rekent alleen mee en geeft geen enkele opdracht."""
    platform_naam = "switch"

    @property
    def is_on(self):
        return self.k.ems.sturen

    @property
    def extra_state_attributes(self):
        return dict(andere_regelingen_actief=self.k.concurrenten())

    async def async_turn_on(self, **_):
        t = await self.k.zet_sturen(True)
        self.async_write_ha_state()
        if t.startswith("geweigerd"):
            raise ServiceValidationError("Vrijgave " + t)

    async def async_turn_off(self, **_):
        await self.k.zet_sturen(False)
        self.async_write_ha_state()


async def async_setup_entry(hass, entry, add):
    add([Sturen(entry.runtime_data, "sturen", "sturen", "mdi:steering")])
