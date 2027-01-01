"""Hulpfuncties: getallen, kwartieren en Nederlandse kalender."""
from datetime import datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

NL = ZoneInfo("Europe/Amsterdam")
KW = 900  # seconden per kwartier


def getal(x):
    """float of None; tekst, bool, nan en oneindig worden None (onbekend is nooit nul, doel 18)."""
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if isfinite(v) else None


def kwartier(t):
    return int(t // KW) * KW


def lokaal(t):
    return datetime.fromtimestamp(t, NL)


def dag(t):
    return lokaal(t).strftime("%Y-%m-%d")


def dagbegin(t, plus=0):
    """Unix-tijd van middernacht (NL) van de dag van t, plus aantal dagen; zomertijd telt vanzelf mee."""
    d = lokaal(t).date() + timedelta(days=plus)
    return int(datetime(d.year, d.month, d.day, tzinfo=NL).timestamp())


def tijd(x):
    """Unix-tijd uit datetime of ISO-tekst met tijdzone; anders None."""
    if isinstance(x, str):
        try:
            x = datetime.fromisoformat(x)
        except ValueError:
            return None
    if not isinstance(x, datetime) or x.utcoffset() is None:
        return None
    return x.timestamp()


def klem(x, laag, hoog):
    return max(laag, min(hoog, x))


def kwantiel(waarden, q):
    """Kwantiel met lineaire interpolatie."""
    v = sorted(waarden)
    if not v:
        return None
    p = q * (len(v) - 1)
    i = int(p)
    return v[i] if i + 1 >= len(v) else v[i] + (p - i) * (v[i + 1] - v[i])
