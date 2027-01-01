from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import ServiceValidationError

from .basis_entiteit import Basis


class Knop(Basis, ButtonEntity):
    platform_naam = "button"

    def __init__(self, k, sleutel, naam, icoon, actie):
        super().__init__(k, sleutel, naam, icoon)
        self.actie = actie

    async def async_added_to_hass(self):
        """Een knop heeft geen toestand die mee moet verversen."""

    async def async_press(self):
        await self.actie()


async def async_setup_entry(hass, entry, add):
    k = entry.runtime_data

    async def reset():
        t = await k.reset()
        if t != "opgeheven":
            raise ServiceValidationError("Noodstop: " + t)

    def hand(actie):
        async def f():
            k.hand(actie, k.hand_w, k.hand_min)
        return f
    add([Knop(k, "noodstop", "noodstop", "mdi:alert-octagon", lambda: k.noodstop("knop in Home Assistant")),
         Knop(k, "noodstop_reset", "noodstop opheffen", "mdi:restore-alert", reset),
         Knop(k, "hand_laden", "hand: laden", "mdi:battery-arrow-up", hand("laden")),
         Knop(k, "hand_ontladen", "hand: huis ondersteunen", "mdi:battery-arrow-down", hand("ontladen")),
         Knop(k, "hand_rust", "hand: rust", "mdi:battery-lock", hand("rust")),
         Knop(k, "kopie", "reservekopie maken", "mdi:content-save", k.kopieer)])
