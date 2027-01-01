from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .basis_entiteit import Basis


class B(Basis, BinarySensorEntity):
    platform_naam = "binary_sensor"

    def __init__(self, k, sleutel, naam, icoon, waarde, klasse=None):
        super().__init__(k, sleutel, naam, icoon)
        self.waarde, self._attr_device_class = waarde, klasse

    @property
    def is_on(self):
        return bool(self.waarde(self.k))


async def async_setup_entry(hass, entry, add):
    k = entry.runtime_data
    add([B(k, "stuurt", "stuurt de batterij", "mdi:steering", lambda k: k.ems.sturen),
         B(k, "storing", "storing", "mdi:alert", lambda k: any(a["kritiek"] for a in k.ems.bewaking.status()["actief"]), BinarySensorDeviceClass.PROBLEM),
         B(k, "noodstop_actief", "noodstop actief", "mdi:alert-octagon", lambda k: k.ems.regelaar.noodstop, BinarySensorDeviceClass.SAFETY)])
