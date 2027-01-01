"""Gesloten kring: het EMS stuurt de nagebootste installatie."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "thuis_ems"))
from kern.basis import KW, kwartier  # noqa: E402
from kern.ems import EMS  # noqa: E402
from kern.instellingen import Instellingen  # noqa: E402


def zet_prijzen(ems, t0, prijzen, zon=None, bron="zonneplan"):
    for n, p in enumerate(prijzen):
        ems.prijzen.versie += 1
        z = p - .13 if zon is None else zon[n]
        ems.prijzen.rij[kwartier(t0) + n * KW] = dict(vol=p, ex=p - .13, zon=z, basis=z, markt=p - .15, bron=bron, t=t0,
                                                      versie=ems.prijzen.versie)


def draai(inst, ems, duur, stap=5, tijdens=None, spoor=None):
    """Laat de kring lopen; plant elke minuut opnieuw en regelt bij elke nieuwe netmeting en elke `stap` seconden."""
    berichten = []
    einde = inst.t + duur
    while inst.t < einde:
        nieuw = inst.stap()
        t = inst.t
        if tijdens:
            tijdens(t, inst, ems)
        if inst.m.get("soc") and ems.wil_plan(t) and (t % 5 == 0):
            bms = dict(v=inst.m["bms_v"][0], laad_a=inst.m["bms_laad_a"][0])
            ems.nieuw_plan(t, inst.m["soc"][0], bms=bms)
        if nieuw or t % stap == 0 or ems.aandrijving.fase == "herstart":
            acties, br = ems.tik(t, dict(inst.m), dict(inst.s), None, dict(inst.sw))
            berichten += [(t, x) for x in br]
            inst.voer_uit(acties)
            if spoor is not None:
                spoor.append((t, inst.accu, inst.m.get("p1", (None,))[0], dict(ems.besluit), acties, inst.soc))
    return berichten
