"""Namen van de instelvelden en de vertaling daarvan naar de indeling die de koppeling gebruikt."""
DOMAIN = "thuis_ems"
PLATFORMEN = ("sensor", "binary_sensor", "select", "switch", "button", "number")

# veld -> soort grootheid; de eenheid van de gekozen entiteit moet daarbij passen
NET = {"net": "vermogen", **{f"fase_{s}_{n}": s for s in ("vermogen", "stroom", "spanning") for n in (1, 2, 3)}, "opwek": "vermogen"}
BATTERIJ = {"batterij_vermogen": "vermogen", "laadstand": "deel", "bms_spanning": "spanning", "bms_laadstroom": "stroom",
            "bms_ontlaadstroom": "stroom", "temperatuur": "temperatuur"}
# veld -> attribuut dat de gekozen entiteit moet hebben
LIJSTEN = {"prijzen": "forecast", "marktprijzen": "times", "zon": "detailedForecast"}
TELLERS = {"teller_afname": "energie", "teller_levering": "energie", "teller_opwek": "energie", "airco_teller": "energie",
           "toestellen": "energie", "buitentemperatuur": "temperatuur"}
GRENZEN = ("capaciteit_kwh", "max_w", "fase_a", "soc_min", "soc_max", "rendement", "slijtage")
GEHEEL = ("saldering_overschot", "herstel_laden")


def instellingen(d):
    """Instellingen voor de kern. Percentages uit het formulier worden delen."""
    u = {n: d[n] for n in (*GRENZEN, *GEHEEL) if n in d}
    if "rendement" in u:
        u["rendement"] = u["rendement"] / 100
    if "soc_min" in u:
        u["herstel_tot"] = u["soc_min"] + 1
    return u


def naar_conf(d):
    """Platte formuliergegevens -> indeling van de koppeling. Niet ingevulde keuzes blijven weg."""
    bronnen = dict(net=d["net"], opwek=d["opwek"], batterij_ontladen_positief=d.get("batterij_ontladen_positief", True),
                   **{f"fase_{s}": [d[f"fase_{s}_{n}"] for n in (1, 2, 3)] for s in ("vermogen", "stroom", "spanning")},
                   **{n: d[n] for n in BATTERIJ}, prijzen=d["prijzen"],
                   **{n: list(d.get(n) or []) for n in ("zon", "teller_afname", "teller_levering", "buitentemperatuur")},
                   **{n: d[n] for n in ("marktprijzen", "teller_opwek", "airco", "airco_teller") if d.get(n)},
                   toestellen={e: e for e in d.get("toestellen") or []})
    omvormer = dict({n: d[n] for n in ("laden_schakelaar", "ontladen_schakelaar", "laden_vermogen", "ontladen_vermogen")},
                    **{n: list(d.get(n) or []) for n in ("laden_eindtijden", "ontladen_eindtijden")})
    conf = dict(bronnen=bronnen, omvormer=omvormer, concurrenten=list(d.get("concurrenten") or []), instellingen=instellingen(d),
                verwachte_instellingen={d["werkmodus"]: d["werkmodus_verwacht"]} if d.get("werkmodus") and d.get("werkmodus_verwacht") else {})
    for n in ("externe_noodstop", "melddienst", "teruggeleverd_dit_jaar_kwh"):
        if d.get(n) is not None and d[n] != "":
            conf[n] = d[n]
    return conf
