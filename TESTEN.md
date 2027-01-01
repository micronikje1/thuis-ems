# Wat is getest

Stand van 1 januari 2027, versie 0.33.6b1.

## Wel getest, alleen in software

| Test | Uitkomst |
|---|---|
| Rekentoetsen en proeven met een nagebootste batterij (`tests`) | 160 van 160 goed |
| Instellen, foute keuzes weigeren, sturen, stoppen, noodstop, opnieuw instellen, verwijderen en dashboard in Home Assistant 2026.10.4 (`tests_ha`) | 7 van 7 goed |
| Installatie via het instelscherm in Home Assistant 2026.12.4 met een nagebootste woning | Gelukt. Sturen stond uit. Na inschakelen volgde de nagebootste batterij de opdracht. |
| Alle 11 tabbladen van het dashboard in die installatie | Geen foutmeldingen. De gegevens voor de grafieken klopten van vorm. |

## Niet getest

- Deze geschoonde versie met een echte omvormer en batterij.
- Installatie via HACS.
- De tekening van de grafieken met de echte apexcharts-card. In de proef is een vervanger gebruikt.
- Andere omvormers, batterijen, leveranciers en éénfaseaansluitingen.
- Home Assistant OS. De proeven draaiden op Windows, met vervangers voor onderdelen die daar ontbreken.

## Zelf draaien

De rekentoetsen hebben alleen Python nodig. Ze duren lang: reken op een half uur of meer.

```
cd tests
python -m unittest test_doelen test_kring
```

De toetsen in Home Assistant draaien op Linux:

```
pip install pytest-homeassistant-custom-component==0.13.375 habluetooth==7.1.2
pytest
```
