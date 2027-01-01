# Thuis EMS voor Home Assistant

[![Controle](https://github.com/micronikje1/thuis-ems/actions/workflows/controle.yml/badge.svg)](https://github.com/micronikje1/thuis-ems/actions/workflows/controle.yml)
[![Versie](https://img.shields.io/github/v/release/micronikje1/thuis-ems?include_prereleases&label=versie)](https://github.com/micronikje1/thuis-ems/releases)
[![HACS](https://img.shields.io/badge/HACS-aangepaste%20repository-41BDF5.svg)](https://hacs.xyz)
[![Licentie](https://img.shields.io/badge/licentie-GPL--3.0-blue.svg)](LICENSE)

**Testversie 0.33.6b1.** Thuis EMS laadt en ontlaadt een thuisbatterij op basis van kwartierprijzen, zon en verbruik. Het doel is de laagste energiekosten, binnen de grenzen van batterij, omvormer en hoofdzekering.

Na de installatie **stuurt het EMS niets**. Het meet en rekent alleen. Sturen begint pas als je zelf de schakelaar aanzet.

> **Let op.** Deze software kan een batterij met hoge vermogens laten laden en ontladen. Gebruik is op eigen risico. De hoofdzekering, de beveiliging van de omvormer en het BMS blijven de echte beveiliging. Dit is geen product van Zonneplan, Solis, Pylontech, Solcast of Home Assistant.

**Inhoud:** [Apparatuur](#voor-welke-apparatuur) · [Nodig](#wat-je-nodig-hebt) · [Installeren](#installeren) · [Testen](#testen-zonder-te-sturen) · [Gaan sturen](#gaan-sturen) · [Verwijderen](#stoppen-en-verwijderen) · [Beperkingen](#bekende-beperkingen) · [Hulp](#hulp-en-meedoen) · [Licentie](#licentie)

*In English: Thuis EMS is a Dutch-language home battery controller for Home Assistant, built for the Zonneplan Nexus (Solis and Pylontech). This is a test version. It does not control anything until you switch it on.*

## Voor welke apparatuur

| Onderdeel | Waarvoor gemaakt |
|---|---|
| Batterijsysteem | Zonneplan Nexus: Solis-omvormer S6-EH3P10K-H-ZP met Pylontech Force H3, 20 kWh |
| Aansluiting | 3 × 25 A, drie fasen |
| Energiecontract | Zonneplan, met prijzen per kwartier |
| Omvormer in Home Assistant | [solis_modbus](https://github.com/Pho3niX90/solis_modbus) |
| Prijzen in Home Assistant | [Zonneplan ONE](https://github.com/fsaris/home-assistant-zonneplan-one) |

Andere omvormers, batterijen, leveranciers en éénfaseaansluitingen zijn **niet getest**. Je kunt andere entiteiten kiezen, maar of de regeling daarmee goed werkt is onbekend.

## Wat je nodig hebt

- Home Assistant 2026.10 of nieuwer.
- Een werkende integratie voor de omvormer, met schakelaars en vermogens voor geforceerd laden en ontladen. Bij solis_modbus heten die *RC Force Battery Charge* en *RC Force Battery Discharge*.
- Een netmeter met het totale vermogen en per fase het vermogen, de stroom en de spanning. De waarden moeten om de paar seconden verversen. Netmeter en batterij mogen hoogstens 45 seconden uit elkaar liggen.
- Een sensor voor het zonvermogen.
- De sensor van Zonneplan met de kwartierprijzen (attribuut `forecast`).

Handig, niet verplicht: [Solcast](https://github.com/BJReplay/ha-solcast-solar) voor de zonverwachting, kWh-tellers, een buitenthermometer en [apexcharts-card](https://github.com/RomRider/apexcharts-card) voor de grafieken op het dashboard.

## Installeren

**Draait er al een integratie met de mapnaam `thuis_ems`? Installeer dit dan niet.** Deze versie gebruikt dezelfde mapnaam en overschrijft haar.

Maak eerst een back-up van Home Assistant.

### Met HACS

[![Openen in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=micronikje1&repository=thuis-ems&category=integration)

Of met de hand:

1. Open HACS, kies de drie puntjes en dan *Aangepaste repositories*.
2. Vul `https://github.com/micronikje1/thuis-ems` in en kies als type *Integratie*.
3. Zoek *Thuis EMS* en download het.
4. Start Home Assistant opnieuw.

### Met de hand

1. Kopieer `custom_components/thuis_ems` naar de map `custom_components` in je configuratiemap.
2. Start Home Assistant opnieuw.

### Instellen

Ga naar *Instellingen → Apparaten en diensten → Integratie toevoegen* en kies *Thuis EMS*. In vijf stappen kies je je eigen entiteiten: netmeter en zon, batterij, omvormer, prijzen en zonverwachting, en grenzen. Het formulier weigert een entiteit met een verkeerde eenheid of zonder het juiste attribuut.

Let vooral op deze velden:

| Veld | Waarom |
|---|---|
| Netvermogen en vermogen per fase | Plus moet afname zijn, min teruglevering. |
| Plus betekent ontladen | Een verkeerd teken geeft verkeerde opdrachten. Controleer het voordat je gaat sturen. |
| Hoofdzekering per fase | Het EMS werkt tot 95 % van deze waarde. |
| Andere regelingen van de batterij | Staat een gekozen regeling aan, dan stuurt het EMS niet. |
| Rendement en slijtage | De voorgestelde waarden zijn aannames. Vul je eigen waarden in als je die kent. |

Later wijzigen kan met *Opnieuw configureren*. Sturen gaat dan altijd uit.

### Dashboard

1. Installeer *apexcharts-card* via HACS.
2. Maak bij *Instellingen → Dashboards* een nieuw dashboard vanaf nul.
3. Open het, kies het potlood, de drie puntjes en *Ruwe configuratie-editor*.
4. Vervang alles door de inhoud van [dashboard/thuis_ems_dashboard.yaml](dashboard/thuis_ems_dashboard.yaml).

Het dashboard gebruikt alleen entiteiten die het EMS zelf maakt. Je hoeft er niets in aan te passen.

## Testen zonder te sturen

Laat de schakelaar *Sturen* uit en kijk minstens een paar dagen mee.

1. **Diagnose → Leeftijd van de metingen:** overal ✅.
2. **Nu:** kloppen de tekens? Laat de batterij laden met de app van de fabrikant. Het vermogen van de batterij moet dan boven nul staan.
3. **Nu:** klopt het huisverbruik ongeveer met wat je verwacht?
4. **Prijzen:** kloppen de prijzen met de app van Zonneplan?
5. **Plan:** ziet het plan er logisch uit?
6. **Financieel:** zolang het EMS niet stuurt, rekent het met een denkbeeldige batterij uit wat het zou hebben gedaan.

Het EMS leert het verbruik van je huis. In het begin rekent het met een aangenomen profiel. De zonverwachting stelt het pas bij na 14 geldige dagen.

## Gaan sturen

Doe dit alleen als je erbij blijft. Zet eerst elke andere regeling van de batterij uit, ook die van de leverancier als die zelf laadt of ontlaadt. Of de eigen sturing van Zonneplan hiernaast kan blijven werken, is niet getest.

1. Zet *Thuis EMS stuurt de batterij* aan.
2. Laad met de hand 5 minuten met 500 W en daarna met 2.000 W. Het gemeten vermogen hoort binnen 150 W of 6 % van de opdracht te blijven, en elke fase onder de waarde van de zekering.
3. Druk tijdens het laden op *Noodstop*. Binnen 60 seconden hoort het vermogen onder 100 W te zijn. Hef de noodstop op en herhaal dit tijdens het ontladen.
4. Laat het laden langer dan 5 minuten doorlopen. Het EMS vernieuwt de opdracht elke 240 seconden.

Gaat een stap mis, zet sturen dan uit en controleer in de app van de fabrikant of de batterij stilstaat.

## Stoppen en verwijderen

- **Stoppen:** zet *Thuis EMS stuurt de batterij* uit en wacht tot beide schakelaars van de omvormer uit staan. Daarna grijpt het EMS niet meer in.
- **Verwijderen:** verwijder *Thuis EMS* bij *Apparaten en diensten*, daarna in HACS, en start opnieuw. De geleerde gegevens worden gewist. Reservekopieën in de map `thuis_ems_kopie` blijven staan.
- **Valt Home Assistant hard uit,** dan verloopt een lopende opdracht vanzelf. Bij de ene omvormer waaraan dit is gemeten duurde dat hoogstens 323 seconden. Controleer dit bij jezelf.

## Bekende beperkingen

- In de nagebootste batterij zakt de laadstand in rust in het ongunstigste geval net onder de ondergrens: 9,989 % bij een grens van 10 %.
- In hetzelfde model gaat per 12 uur 0,19 tot 0,25 kWh uit de batterij naar het net, door plotselinge veranderingen in het verbruik.
- Bij een plotselinge last kan een fase in het model hoogstens 18 seconden per keer boven 25 A komen.
- De temperatuur is die van de omvormer, niet die van de batterijcellen.
- Kosten en besparing zijn berekend. Het is geen factuur.
- Namen, meldingen en dashboard zijn in het Nederlands. Alleen het instelscherm is ook in het Engels.

Wat het EMS wel en niet moet doen staat in [DOELSTELLINGEN.md](DOELSTELLINGEN.md). Wat is getest staat in [TESTEN.md](TESTEN.md).

## Hulp en meedoen

Meld een probleem of idee via [Issues](https://github.com/micronikje1/thuis-ems/issues). Meehelpen met de code kan ook, zie [CONTRIBUTING.md](CONTRIBUTING.md). Wat er per versie verandert staat in [CHANGELOG.md](CHANGELOG.md).

## Privacy

Thuis EMS stuurt zelf geen gegevens naar internet. Alles blijft in Home Assistant. Kies je een meldingsdienst, dan gaan de meldingen langs die dienst. Het tabblad *Diagnose* toont de namen van je entiteiten. Kijk een schermafdruk na voordat je hem deelt.

## Licentie

Copyright (C) 2027 micronikje1

Thuis EMS is vrije software onder de GNU General Public License, versie 3 (GPL-3.0-only). Je mag het gebruiken, wijzigen en verspreiden. Verspreid je een gewijzigde versie, dan moet dat onder dezelfde licentie en met de broncode. Er is geen garantie. De volledige tekst staat in [LICENSE](LICENSE).
