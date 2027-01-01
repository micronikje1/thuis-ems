"""Alle grenzen en regelwaarden op één plaats. De doelnummers staan in DOELSTELLINGEN.md.

Herkomst: A = vaste grens uit de doelen, M = gemeten aan één installatie (Zonneplan Nexus), P = proefwaarde.
Een M- of P-waarde kan op een andere installatie anders uitvallen.
"""
from dataclasses import dataclass, fields

from .basis import getal


@dataclass
class Instellingen:
    # harde grenzen (doel 11 en 12)
    soc_min: float = 10            # A, %
    soc_stap: float = 1            # M, de laadstand komt binnen als heel procent; hoe er wordt afgerond is niet bekend
    soc_max: float = 95            # A, %
    max_w: float = 9000            # A, DC per richting
    fase_a: float = 25             # A, per fase
    fase_deel: float = 0.95        # P, werkgrens 23,75 A
    fase_stap: float = 1           # M, ampère: sommige slimme meters kappen de stroom af op hele ampères (14,9 A wordt 14 A)
    fase_blind: float = 5          # P, ampère: verklaart het vermogen meer stroom niet, dan is de richting van die stroom onbekend
    fase_kijk_s: float = 25        # P, s: de zwaarste van de fasemetingen in dit tijdvak telt
    # batterijmodel
    capaciteit_kwh: float = 20     # instelbaar
    rendement: float = 0.92        # P, heen en terug
    slijtage: float = 0.02         # P, euro per geladen kWh DC
    omzet_laden: float = 0.985     # M, DC/AC
    omzet_ontladen: float = 0.981  # M, AC/DC
    rustverlies_w: float = 40      # M, BMS-stroom -0,1 A in rust; de laadstand zelf kan sneller dalen
    p17_uren: int = 48             # P, periode na de bekende prijzen waarvoor de eindvoorraad waarde heeft
    uitstel: float = 0.00003       # P, euro/kWh per kwartier uitstel van netladen (0,3 cent per dag)
    # laadgrens van het BMS bij hoge laadstand (M)
    bms_curve: tuple = ((89, 10), (88, 20))
    bms_blijvend_a: float = 20
    bms_blijvend_soc: float = 85
    # temperatuur van de omvormer (P): 0 W op of onder de nulwaarde, daarboven
    # 25% plus 7,5% per graad; dezelfde afbouw naar 0 W in de laatste 5 graden onder temp_hoog
    temp_hoog: float = 55
    temp_nul_laden: float = 0
    temp_nul_ontladen: float = -10
    temp_begin: float = 0.25
    temp_per_graad: float = 0.075
    # maximale meetouderdom en onderling verschil, s (P)
    oud_p1: float = 30
    oud_p1_stop: float = 60
    oud_fase: float = 30
    oud_omvormer: float = 60
    oud_pv: float = 60
    oud_bms: float = 120
    oud_temp: float = 600
    verschil: float = 45           # P, netmeting tegenover batterij- en opwekmeting
    balans_min_w: float = -300     # P
    balans_max_w: float = 25000    # P
    # geldigheid van het plan
    plan_geldig_s: float = 180     # P
    reserve_geldig_s: float = 6 * 3600
    plan_elke_s: float = 60        # P
    # schakelen
    drempel_w: float = 40          # P
    importmarge_w: float = 20      # P
    demping: float = 0.7           # P, aandeel van een stijging per netmeting bij ontladen
    stijging_bevestigen: bool = True   # P, stijgend verbruik telt pas na twee netmetingen
    vasthouden_s: float = 60       # P, 10 W vasthouden voordat de opdracht wordt beëindigd
    hyst_soc: float = 0.5          # P, procentpunt
    houd_w: float = 10             # P, laagste opdracht terwijl de schakelaar aan blijft; 0 W met schakelaar aan is niet beproefd
    # opdracht en terugmelding
    bevestig_s: float = 60         # P
    herstart_s: float = 240        # M, opdracht vervalt na 278-323 s
    herstart_rust_s: float = 15    # M, eerste meting na herstart mediaan 14 s
    stilstand_s: float = 35        # P
    pogingen: int = 5              # P, herhalingen buiten gepland netladen
    netladen_volhouden: bool = True    # False = begrensd, net als andere opdrachten
    te_hoog_s: float = 30          # P, zo lang mag de omvormer na de eerste 15 s op te veel vermogen blijven staan; daarna stoppen
    pauze_s: float = 300           # P, wachttijd na uitgeputte pogingen
    stap_w: float = 10             # M, registerstap
    tolerantie_w: float = 150      # P
    # bijladen op de ondergrens (doel 12): start bij een gemelde 10%, want in rust daalt de laadstand verder
    herstel_laden: bool = True     # False = niet bijladen
    herstel_w: float = 2000        # P
    herstel_tot: float = 11        # P
    herstel_min_s: float = 180     # P, 0,1 kWh bij 2.000 W; voorkomt korte laadbeurten rond een meetstap
    # proefgrenzen voor doel 8
    export_s: float = 60
    export_kwh: float = 0.1
    # prognose
    leer_n: int = 14
    leer_min: int = 5
    kansen: tuple = (0.3, 0.4, 0.3)          # P, lage / verwachte / hoge opwek
    vraag_q: tuple = (0.8, 0.5, 0.3)         # P, bijbehorend verbruikskwantiel
    zon_paren: int = 14
    zon_stap: float = 0.05
    zon_min: float = 0.5
    zon_max: float = 1.5
    zon_oud_s: float = 12 * 3600
    # gemeten opwek stelt de zonverwachting van de eerstvolgende uren bij (P)
    zon_meet: float = 0.95         # aandeel van de afwijking dat in het lopende kwartier telt
    zon_meet_s: float = 5 * 3600   # daarna gelijkmatig aflopend naar nul
    zon_glad_s: float = 180        # s, tijdconstante van het gemiddelde van de gemeten opwek
    # tarief (doel 2 en 3)
    bonus_kwh: float = 7500
    saldering_overschot: bool = False
    # doel 18 en 21
    registratie_kwh: float = 0.1
    registratie_deel: float = 0.02
    dekking: float = 0.98
    bewaar_dagen: int = 35
    # handbediening (doel 17)
    hand_max_s: float = 4 * 3600

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if f.type == "float":
                g = getal(v)
                if g is None:
                    raise ValueError(f"instelling {f.name} is geen getal")
                setattr(self, f.name, g)
        # de afgesproken grenzen kunnen alleen strenger worden
        if not 10 <= self.soc_min < self.soc_max <= 95:
            raise ValueError("laadstand moet binnen 10-95% blijven (doel 12)")
        if self.soc_stap < 1 or self.herstel_tot < self.soc_min + 1:
            raise ValueError("de stopmarge is minstens één meetstap van 1% (doel 12)")
        if not 0 < self.max_w <= 9000:
            raise ValueError("vermogen hoogstens 9.000 W (doel 11)")
        if not 0 < self.fase_a <= 25 or not 0.5 <= self.fase_deel <= 1:
            raise ValueError("fasegrens hoogstens 25 A (doel 11)")
        if self.fase_stap < 1 or self.fase_kijk_s < 25 or not 0 <= self.fase_blind <= 5:
            raise ValueError("fasebewaking mag niet ruimer dan de standaard (doel 11)")
        if self.temp_hoog > 55 or self.temp_nul_laden < 0 or self.temp_nul_ontladen < -10 or not 0 <= self.temp_begin <= .25 \
                or not 0 < self.temp_per_graad <= .075:
            raise ValueError("temperatuurgrenzen mogen niet ruimer dan de standaard (doel 11)")
        if not 0.5 <= self.rendement <= 1 or self.capaciteit_kwh <= 0 or self.slijtage < 0:
            raise ValueError("batterijmodel ongeldig")
        if not 0 <= self.zon_meet <= 1 or self.zon_meet_s < 900 or self.zon_glad_s <= 0:
            raise ValueError("bijstelling van de zonverwachting ongeldig")
        if self.herstart_s > 270:
            raise ValueError("herstart moet vóór het gemeten verval van 278 s liggen")
        if abs(sum(self.kansen) - 1) > 1e-6 or len(self.kansen) != 3 or len(self.vraag_q) != 3:
            raise ValueError("drie scenario's met samen kans 1")

    @property
    def eta(self):
        return self.rendement ** 0.5

    def temp_deel(self, t, nul):
        """Toegestaan deel van het vermogen bij omvormertemperatuur t."""
        if t <= nul:
            return 0.0
        return min(1.0, self.temp_begin + (t - nul) * self.temp_per_graad) * max(0.0, min(1.0, (self.temp_hoog - t) / 5))

    @property
    def bodem(self):
        """Laagste laadstand waartoe wordt ontladen: één meetstap boven de ondergrens. Zo blijft de werkelijke stand
        op of boven 10%, hoe de batterij ook afrondt. Geldt voor planner, regeling en boekhouding (doel 12)."""
        return self.soc_min + self.soc_stap

    @property
    def ruimte_kwh(self):
        return self.capaciteit_kwh * (self.soc_max - self.bodem) / 100
