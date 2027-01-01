from homeassistant.components.number import NumberEntity, NumberMode

from .basis_entiteit import Basis


class Getal(Basis, NumberEntity):
    platform_naam = "number"
    _attr_mode = NumberMode.BOX

    def __init__(self, k, sleutel, naam, icoon, veld, laag, hoog, stap, eenheid):
        super().__init__(k, sleutel, naam, icoon)
        self.veld = veld
        self._attr_native_min_value, self._attr_native_max_value, self._attr_native_step = laag, hoog, stap
        self._attr_native_unit_of_measurement = eenheid

    @property
    def native_value(self):
        return getattr(self.k, self.veld)

    async def async_set_native_value(self, value):
        setattr(self.k, self.veld, float(value))
        self.async_write_ha_state()


async def async_setup_entry(hass, entry, add):
    k = entry.runtime_data
    add([Getal(k, "hand_vermogen", "handvermogen", "mdi:flash", "hand_w", 0, k.ems.i.max_w, 10, "W"),
         Getal(k, "hand_duur", "handduur", "mdi:timer", "hand_min", 1, k.ems.i.hand_max_s / 60, 1, "min")])
