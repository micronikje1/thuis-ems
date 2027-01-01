import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "custom_components", "thuis_ems"))
sys.path.insert(0, os.path.join(HIER, "..", "simulatie"))
from datetime import datetime, timedelta  # noqa: E402

from installatie import Installatie  # noqa: E402,F401
from kring import draai, zet_prijzen  # noqa: E402,F401
from kern.aandrijving import LADEN, ONTLADEN, Aandrijving  # noqa: E402,F401
from kern.basis import KW, NL, dagbegin, kwartier, lokaal  # noqa: E402,F401
from kern.bewaking import Bewaking  # noqa: E402,F401
from kern.boekhouding import Boekhouding  # noqa: E402,F401
from kern.ems import EMS  # noqa: E402,F401
from kern.instellingen import Instellingen  # noqa: E402,F401
from kern.planner import Planner  # noqa: E402,F401
from kern.prijzen import Prijzenboek  # noqa: E402,F401
from kern.prognose import Verbruik, Zon  # noqa: E402,F401
from kern.regelaar import Regelaar  # noqa: E402,F401


def op(tekst):
    return datetime.fromisoformat(tekst).replace(tzinfo=NL).timestamp()


STOP = [("schakel", LADEN, False), ("schakel", ONTLADEN, False), ("vermogen", LADEN, 0), ("vermogen", ONTLADEN, 0)]
T0 = op("2026-12-29T00:00:00")
T27 = op("2027-01-12T00:00:00")


def regel(t, vol, zon=None, basis=None, markt=None, duur=900):
    """Eén prijsregel zoals de Zonneplan-integratie die geeft (bedragen in 1e-7 euro, vergoeding exclusief btw)."""
    a = datetime.fromtimestamp(t, NL)
    r = dict(start_date=a, end_date=datetime.fromtimestamp(t + duur, NL),
             price_tax_included=dict(amount=round(vol * 1e7)), price_tax_excluded=dict(amount=round((vol - .13) * 1e7)))
    for k, v in (("return_price", zon), ("return_price_base", basis), ("epex_price", markt)):
        if v is not None:
            r[k] = dict(amount=v / 1.21)
    return r


def meting(t, p1=500, accu=0, soc=50, pv=0, fase=None, **k):
    p = p1[0] if isinstance(p1, tuple) else p1
    f = fase or [p / 3] * 3
    m = dict(p1=p1, accu=accu, soc=soc, pv=pv, bms_v=(410, t), bms_laad_a=(50, t),
             bms_ontlaad_a=(50, t), temp=(20, t))
    m = {a: b if isinstance(b, tuple) else (b, t) for a, b in m.items()}
    for n in (1, 2, 3):
        m[f"fase{n}"], m[f"stroom{n}"], m[f"spanning{n}"] = (f[n - 1], t), (int(abs(f[n - 1]) / 232), t), (232, t)
    m.update({a: (b if isinstance(b, tuple) else (b, t)) for a, b in k.items()})
    return m


def ems(t0=T0, prijzen=None, zon=None, soc=50, plan=True, sturen=False, **inst):
    e = EMS(Instellingen(**inst))
    zet_prijzen(e, t0, prijzen if prijzen is not None else [.30] * 96, zon)
    if plan:
        e.nieuw_plan(t0 + 1, soc)
    e.sturen = sturen
    return e


def besluit(e, t, **m):
    """Besluit in rust: de batterij doet precies wat gemeten is."""
    e.regelaar.p1_t, e.regelaar.fase_t, e.denkbeeldig = None, None, False
    e.regelaar.fase_hist.clear()                      # elke aanroep staat op zichzelf
    e.tik(t, meting(t, **m), {LADEN: (False, t), ONTLADEN: (False, t)})
    return e.besluit
