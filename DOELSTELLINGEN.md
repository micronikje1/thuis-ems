# Doelstellingen van Thuis EMS

Dit zijn de 22 doelstellingen waarop het EMS is gebouwd. De nummers komen terug in de code en in de tests, bijvoorbeeld "doel 11".

- **Doel, toelichting en extra regels** beschrijven wat het EMS hoort te doen.
- **Controle** beschrijft hoe je dat kunt nagaan.
- **Stand in deze versie** zegt wat is gebouwd en wat openstaat. Geen enkele doelstelling is volledig aangetoond met een echte installatie.

De getallen 9.000 W, 3 × 25 A, 10% en 95% horen bij de installatie waarvoor het EMS is gemaakt. Je eigen grenzen kies je bij het instellen. *P1* is de netmeter, *SoC* de laadstand, *BMS* de eigen beveiliging van de batterij en *PV* de zonnepanelen.

## Overzicht

| Nr. | Doelstelling |
|---|---|
| 1 | Laagste kosten |
| 2 | Aparte prijzen |
| 3 | Tariefmodel 2026 en 2027 |
| 4 | Rangorde |
| 5 | Overschot laden |
| 6 | Zon en net samen |
| 7 | Grootverbruikers |
| 8 | Niet naar het net |
| 9 | Dekking en melding |
| 10 | Negatieve prijs |
| 11 | Vermogen en fasen |
| 12 | Laadstand |
| 13 | Prijzen van morgen |
| 14 | Zon |
| 15 | Rustig schakelen |
| 16 | Uitval |
| 17 | Eén regelaar |
| 18 | Meetkwaliteit |
| 19 | Verbruiksprofiel |
| 20 | Bewaking |
| 21 | Rapportage |
| 22 | Vrijgave |

## 1. Laagste kosten

**Doel.** Het EMS dekt de elektriciteitsvraag van de woning tegen de laagste verwachte totale kosten over de planningshorizon, binnen harde veiligheids- en technische grenzen en volgens de vastgelegde bedrijfsregels.

**Toelichting.** Totale kosten omvatten de kosten van netafname, verminderd met de terugleveropbrengsten. Energieverliezen en de waarde van de resterende batterijlading aan het einde van de planningshorizon worden correct verwerkt. Extra batterijslijtage door gebruik weegt onderbouwd en proportioneel mee, passend bij de batterij en het gebruikspatroon. Bij iedere laadbeslissing telt binnen deze voorwaarden welk plan vanaf dat moment het grootste verwachte netto voordeel oplevert.

De kostenoptimalisatie volgt de rangorde uit doelstelling 4 en blijft binnen de bindende bedrijfsregels. Het verplicht benutten van stroomoverschot volgens doelstelling 5 krijgt daarbij voorrang op het prijsplan.

**Extra regels**

- Met de batterij zijn de totale kosten lager dan die van dezelfde woning zonder batterij. Dit is een minimumeis; het doel blijft de laagste kosten.
- Energie die na de planperiode overblijft, krijgt de waarde van haar verwachte nut daarna: de laagste bekende afnameprijs min slijtage, begrensd door de verwachte huisvraag over 48 uur. Die 48 uur is een proefwaarde.

**Controle.** Vergelijk het gekozen plan met haalbare alternatieven bij gelijke uitgangspunten en dezelfde planningshorizon. Houd daarbij dezelfde veiligheids- en technische grenzen en bindende bedrijfsregels aan. Leg de berekende totale kosten en de gevolgde prioriteiten vast.

**Stand in deze versie.** Rekent elke minuut een plan met drie scenario's, verliezen, rustverlies, slijtage en eindwaarde. Open: een gemeten kostenvergelijking. Het rendement van 92% is een aanname.

## 2. Aparte prijzen

**Doel.** Het EMS gebruikt afzonderlijke tijdreeksen voor de werkelijke afnameprijs en de werkelijke terugleverprijs.

**Toelichting.** De afnameprijs en terugleverprijs zijn afzonderlijke waarden per tijdvak. Ze mogen uit dezelfde bron komen en worden onafhankelijk verwerkt. Iedere reeks bevat de voor die richting geldende variabele bedragen volgens het energiecontract, in euro per kWh. De prijzen zijn gekoppeld aan expliciete begin- en eindtijden van de leveringstijdvakken.

Afname wordt gewaardeerd tegen de afnameprijs en teruglevering tegen de terugleverprijs. Positieve terugleverprijzen zijn opbrengsten; negatieve terugleverprijzen zijn kosten. Nulprijzen zijn geldige waarden. Ontbrekende prijzen krijgen expliciet de status onbekend.

Het gebruik van afgeleide prijzen vereist een vastgelegde contractregel.

**Extra regels**

- Leg per prijs ook de bron en de geldigheid vast.
- Passeert een kwartier de grens van 7.500 kWh teruglevering per kalenderjaar, dan wordt de teruglevering in dat kwartier gesplitst over beide prijzen.

**Controle.** Test met fictieve prijzen van €0,25/kWh voor afname en €0,08/kWh voor teruglevering: 1 kWh afname kost €0,25 en 1 kWh teruglevering levert €0,08 op. Herhaal de toets met nulprijzen, negatieve prijzen en ontbrekende waarden.

**Stand in deze versie.** Gebouwd, met bron en versie per prijs. Open: controle met een echte afrekening.

## 3. Tariefmodel 2026 en 2027

**Doel.** Het EMS ondersteunt het tariefmodel 2026 met saldering en het tariefmodel vanaf 2027 zonder saldering en past per leveringstijdvak automatisch het juiste model toe.

**Toelichting.** Voor 2026 worden saldering, de relevante afrekenperiode en de salderingspositie verwerkt volgens de wet en de contractafrekening. Bij Zonneplan blijven verschillen in dynamische kwartierprijzen meetellen. Vanaf 1 januari 2027 om 00:00 uur Nederlandse tijd (Europe/Amsterdam) worden afname en teruglevering zonder saldering gewaardeerd. Bij een planning over de jaarwisseling geldt voor ieder tijdvak het bijbehorende model.

Tarieven, belastingen, btw, opslagen, terugleververgoedingen en eventuele kosten of bonussen worden per geldigheidsperiode volgens het contract vastgelegd. De afzonderlijke prijsreeksen uit doelstelling 2 blijven van toepassing. Beide modellen blijven beschikbaar voor controles en herberekeningen. Planning, sturing en kostenrapportage gebruiken voor hetzelfde leveringstijdvak dezelfde tariefregels.

**Controle.** Toets beide modellen met dezelfde fictieve meetreeks. Controleer voor 2026 zowel teruglevering binnen de salderingsgrens als een jaaroverschot. Test 31 december 2026 23:45 en 1 januari 2027 00:00 (Europe/Amsterdam), inclusief een planning over die grens. Vergelijk de uitkomsten met een handberekening.

**Stand in deze versie.** Wisselt per kwartier op 1 januari 2027 om 00.00 uur. Open: bevestiging met echte prijzen. De regel dat een maandgemiddelde nooit negatief is, zit er niet in. Welke regel geldt bij een marktprijs tussen − € 0,02 en € 0,00 is onbekend; zulke kwartieren gelden als betwist.

## 4. Rangorde

**Doel.** Bij conflicten geldt de rangorde: 1 veiligheid en noodstop, 2 technische grenzen (inclusief de SoC-grenzen uit doelstelling 12), 3 bindende bedrijfsregels (doelstellingen 5, 8 en 10), 4 kostenoptimalisatie (doelstellingen 1 en 6). Het EMS voert alleen acties uit die aan niveau 1 en 2 voldoen; niveau 3 gaat voor niveau 4.

**Toelichting.** Een actieve noodstop of veiligheidsblokkering onderbreekt de normale EMS-aansturing en activeert de vooraf vastgelegde veilige toestand. Prijsplannen, zelfverbruik, handmatige EMS-opdrachten en normale wachttijden kunnen deze blokkering niet opheffen. Alle EMS-opdrachten blijven binnen de actuele grenzen van BMS, batterij, omvormer en netaansluiting, waaronder vermogen, stroom, temperatuur en toegestane laadstatus (SoC). Bij meerdere gelijktijdige grenzen bepaalt de strengste toepasselijke grens de toelaatbare opdracht.

Ook stopacties en herstart blijven binnen de veilige bedrijfsgrenzen. Het EMS omzeilt geen onafhankelijke hardware- of BMS-beveiligingen. Een handmatig geactiveerde noodstop blijft vergrendeld tot expliciete reset en veilige herstartvoorwaarden. Het EMS registreert de oorzaak, de uitgevoerde stopactie en de terugmelding.

Zonder geldige terugmelding wordt de veilige toestand niet als bevestigd gemarkeerd. Een lager niveau verruimt nooit een hoger niveau. De term 'harde bedrijfsregels' betekent in dit document niveau 1 tot en met 3. Op niveau 3 verplicht doelstelling 5 het laden en verbieden doelstellingen 8 en 10 het ontladen; zij blijven binnen niveau 1 en 2 en beperken elkaar niet.

**Extra regels**

- Leg bij elke ingreep ook de doorslaggevende regel vast.

**Controle.** Simuleer gelijktijdige laad- of ontlaadvragen met een noodstop, veiligheidsblokkering of beperkte BMS-limiet. Toets ook een resetverzoek met een nog actieve blokkering. Controleer prioriteit, begrenzing, stopactie en registratie. Verifieer de terugmelding afzonderlijk voordat de werking als aangetoond geldt.

**Stand in deze versie.** Elke beslissing toont niveau en reden. De noodstop blijft vergrendeld, ook na een herstart. Open: een fysieke noodstopproef.

## 5. Overschot laden

**Doel.** Het EMS laadt de batterij verplicht met het werkelijk beschikbare stroomoverschot tot de toegestane maximale laadstatus (95%, doelstelling 12), zolang het overschot aanwezig is en veiligheid en technische grenzen dit toelaten.

**Toelichting.** Het werkelijke opwekoverschot is de actuele PV-opwek minus het huisverbruik volgens doelstelling 18, op één AC-basis en vóór het batterijvermogen. De P1-meter (som van de fasen; positief is afname, negatief is teruglevering) is een controle en een snelle terugmelding, geen definitie: bij gecombineerd laden volgens doelstelling 6 kan de P1 afname tonen terwijl er nog overschot wordt benut. Het EMS bepaalt het overschot met geldige, actuele metingen en een vastgelegde meet- en regelmarge. Het laadvermogen volgt het beschikbare overschot, begrensd door de actuele laadlimieten.

Maximum betekent de toegestane maximale laadstatus (SoC). Deze regel krijgt geen lagere, prijsafhankelijke doel-SoC als extra bovengrens. Binnen de veiligheids- en technische grenzen heeft overschotladen voorrang op prijsoptimalisatie. Een ongunstig laadadvies of berekende slijtagevergoeding blokkeert het overschotladen niet.

Deze keuze kan afwijken van het financieel gunstigste plan. Als het laden de netteruglevering naar nul brengt, blijft het EMS het aanhoudende overschot benutten. De overschotbepaling houdt rekening met het bestaande batterijvermogen; batterijontlading wordt niet als extra opwek gezien. Bij afnemend overschot daalt het laadvermogen.

De laadplicht vervalt uitsluitend bij: maximale SoC; een veiligheids- of technische blokkering (niveau 1 en 2 van doelstelling 4, waaronder een actieve noodstop); of een ongeldige of ontbrekende noodzakelijke meting (doelstellingen 16 en 18). De plicht geldt in elke bedrijfsstand. Handbediening kan het overschotladen niet opheffen (doelstelling 17). Bij EMS uit of uitval van Home Assistant moet de vastgelegde toestand van de omvormer het overschot blijven benutten (doelstellingen 16 en 17); dat wordt getoetst.

Wachttijden uit doelstelling 15 vertragen het overschotladen niet. Bij een wissel van ontladen naar laden duren de vereiste stop en terugmelding hooguit de vastgelegde bevestigingstijd; die vertraging blijft zichtbaar in de registratie. Een afwijking is een periode waarin het overschot de vastgelegde drempel overschrijdt, de SoC onder het maximum ligt, geen blokkering of vervalvoorwaarde geldt en de batterij langer dan de toegestane reactietijd niet met het overschot laadt. Iedere afwijking wordt vastgelegd met vermogen (W), duur en energie (Wh).

Eventueel aanvullend netladen wordt afzonderlijk volgens het prijsplan en de overige afspraken beoordeeld.

**Controle.** Simuleer overschot bij een lagere doel-SoC en een ongunstig prijsadvies. Controleer doorladen bij nul netvermogen, volgen van wisselend overschot en begrenzing door BMS en maximale SoC. Test ook noodstop en teruglevering door batterijontlading zonder opwekoverschot. Verifieer laadopdrachten en gemeten vermogens. Het criterium is geslaagd als geen afwijking langer duurt dan de toegestane reactietijd; leg per meetperiode het aantal afwijkingen, de maximale duur en de afwijkende energie (Wh) vast. Toets het overschotladen ook bij handbediening, EMS uit en uitval van Home Assistant. In de winter is weinig overschot beschikbaar: toets eerst met vastgelegde meetreeksen en daarna fysiek op een dag met aantoonbaar overschot. Een proef zonder overschot geldt niet als bewijs voor deze doelstelling.

**Stand in deze versie.** Gebouwd, ook zonder prijs of plan en in elke bedrijfsstand. **Niet gehaald:** bij uitval van Home Assistant laadt het EMS geen overschot. Dat kan alleen de omvormer zelf oplossen.

## 6. Zon en net samen

**Doel.** Het EMS mag zonnestroomoverschot-laden combineren met aanvullend netladen, voor zover dit nodig is voor de verwachte huisondersteuning en past in het plan met de laagste verwachte totale kosten volgens doelstelling 1, binnen veiligheid en technische grenzen.

**Toelichting.** De noodzaak van het extra netdeel volgt uit de tijdgebonden woningvraag, beschikbare batterijlading, verwachte zonnestroom en onderbouwde onzekerheidsmarges. Het netdeel dient de voorziene huisondersteuning. Het EMS vergelijkt haalbare plannen met en zonder aanvullend netladen over dezelfde horizon en onder dezelfde bedrijfsregels. Afzonderlijke afname- en terugleverprijzen, het geldende tariefmodel, energieverliezen, extra slijtage en de eindwaarde van de batterijlading tellen mee.

Het beschikbare overschot uit doelstelling 5 wordt eerst benut. Het economisch onderbouwde netdeel kan daar bovenop komen in één totale laadopdracht. Bij beperkte laadruimte wordt eerst het aanvullende netdeel verminderd. Het netdeel krijgt een afzonderlijk onderbouwde doelenergie of doel-SoC.

De maximale SoC voor overschotladen vormt geen automatisch netlaaddoel. Zodra het netlaaddoel is bereikt of vervalt, stopt het netdeel en blijft het toegestane overschotladen actief. Tijdens gecombineerd laden kan de P1-meter netafname aangeven. Dit schakelt het benutten van nog aanwezig opwekoverschot niet uit.

Veiligheid, noodstop en actuele laad- en netlimieten blijven volgens doelstelling 4 leidend.

**Extra regels**

- Reserveer laadruimte voor later zonneoverschot als dat goedkoper is.

**Controle.** Simuleer overschot met een handmatig nagerekend voordelig netlaadplan voor latere woningvraag. Toets gecombineerd laden, positieve P1-afname en begrenzing met voorrang voor overschot. Laat noodzaak of economisch voordeel vervallen: alleen het netdeel stopt. Controleer ook het bereiken van het netlaaddoel en de voorrang van de noodstop.

**Stand in deze versie.** Eén opdracht; het netdeel krimpt eerst. Open: fysiek bewijs.

## 7. Grootverbruikers

**Doel.** Het EMS houdt in de actuele regeling en de verbruiksprognose rekening met elektrische grootverbruikers, hun gebruiksprofiel, verwachte gebruiksduur en gelijktijdigheid, binnen veiligheid, technische grenzen en vastgelegde gebruiksvoorwaarden.

**Toelichting.** Dit betreft onder meer airco, inductiekoken, elektrische verwarmingselementen, vaatwasser en wasmachine. Actueel vermogen en piekvermogen (W of kW) worden onderscheiden van het energiegebruik over een periode of programma (kWh). De prognose gebruikt waar beschikbaar apparaatmetingen, bedrijfsstatus, geplande inzet, verwachte looptijd en weersafhankelijke vraag. Zonder individuele metingen gebruikt het EMS de gemeten totaallast en een onderbouwd verbruiksprofiel.

Bronnen en onzekerheden blijven herkenbaar. Basisprofiel en afzonderlijk gemodelleerde apparaten sluiten op elkaar aan: hetzelfde verbruik wordt eenmaal geteld. Starten, stoppen en relevante belastingwijzigingen leiden tot aanpassing van de verwachte huisvraag en het beschikbare opwekoverschot. De totale belasting en belasting per fase worden getoetst aan de grenzen uit doelstelling 4.

Het EMS past laad- en ontlaadopdrachten daarop aan, waaronder het zo nodig verminderen van aanvullend netladen, volgens doelstellingen 1, 5 en 6. Aanpassen van starttijd, temperatuur of schakelstand gebeurt uitsluitend volgens vastgelegde gebruikersinstellingen per apparaat. Comfort, gewenste eindtijden en voorwaarden voor het onderbreken van programma's worden gerespecteerd.

**Extra regels**

- Schat van grootverbruikers ook de startkans.

**Controle.** Simuleer een plotselinge inductiepiek, een vaatwasprogramma met wisselend vermogen, langdurige verwarming en gelijktijdig gebruik. Controleer de bijgestelde prognose, het eenmaal getelde energiegebruik, de laad- en ontlaadreactie en de fasebelasting. Toets ook ontbrekende apparaatmetingen en het respecteren van de gebruiksvoorwaarden.

**Stand in deze versie.** De airco kan een eigen model krijgen als je een kWh-teller kiest. Andere apparaten met een kWh-teller krijgen een startkans. Apparaten zonder teller zitten in het totale verbruik.

## 8. Niet naar het net

**Doel.** Batterijontlading is uitsluitend toegestaan voor het resterende verbruik van de woning na actuele opwek. Het EMS mag geen batterijvermogen voor teruglevering aan het elektriciteitsnet inzetten.

**Toelichting.** Het verbod geldt voor alle opgeslagen energie, ongeacht of die uit zon of netstroom afkomstig is. Directe opwek kan wel worden teruggeleverd na toepassing van het verplichte overschotladen uit doelstelling 5. Planner, regelaar en handmatige EMS-opdrachten respecteren deze bindende bedrijfsregel. Prijsplannen geven geen uitzondering.

Het ontlaadvermogen wordt op dezelfde vermogensbasis begrensd tot het resterende woningtekort na actuele opwek, binnen doelstellingen 1 en 4. De controle gebruikt de totale P1-netuitwisseling (som van de fasen) en voldoende tijdsgelijke metingen van batterijvermogen en opwek. Fasegrenzen uit doelstellingen 4 en 7 blijven gelden. Gelijktijdige batterijontlading en netto teruglevering worden als afwijking geregistreerd.

Bij afnemende huisvraag of toenemende opwek wordt ontladen teruggenomen. Als woningtekort of netuitwisseling niet betrouwbaar bepaalbaar is, worden ontlaadopdrachten geblokkeerd. De terugmelding moet bevestigen dat de gekozen toestand ongewenste ontlading daadwerkelijk verhindert. Meetnauwkeurigheid, regelvertraging en een eventuele kleine importmarge worden vastgelegd en getest.

Kortdurende overschrijdingen blijven zichtbaar als afwijking. Een absolute garantie van nul batterij-export is pas aangetoond na validatie van de volledige installatie.

**Extra regels**

- Het verbod geldt ook bij een hoge terugleververgoeding.
- Nul geplande en nul opgedragen teruglevering uit de batterij. Onbedoelde teruglevering wordt gemeten en begrensd. Proefwaarden: hooguit 60 seconden per keer en 0,1 kWh per dag.

**Controle.** Test zonder zon met wisselende huisvraag, het plotseling uitschakelen van een grootverbruiker, toenemende PV-opwek en een exportgericht prijsverzoek. Toets ook ongeldige metingen en ongewenst doorontladen na een stopopdracht. Beoordeel tijdreeksen van batterij, opwek en P1, inclusief piekvermogen, duur en energie van afwijkingen; een dagsaldo alleen volstaat niet.

**Stand in deze versie.** Ontladen volgt alleen het gemeten tekort. **Proefgrens niet gehaald in het model:** 0,19 tot 0,25 kWh teruglevering uit de batterij per 12 uur.

## 9. Dekking en melding

**Doel.** (a) Het EMS plant en bewaakt voldoende bruikbare batterijenergie voor de verwachte huisondersteuning, binnen de harde bedrijfsregels. Een economisch lagere reserve vereist onderbouwing volgens doelstelling 1. (b) Elk tekort, elke geblokkeerde huisondersteuning en elke economische afwijking worden gemeld.

**Toelichting.** De benodigde energie per tijdvak volgt uit verwachte huisvraag, direct bruikbare opwek, verliezen, laadmomenten en een onderbouwde onzekerheidsmarge. Dekkingsperiode en laaddeadlines zijn zichtbaar. Nieuwe verwachtingen leiden tot herberekening. Beschikbaar is bruikbare energie boven de harde minimumreserve, rekening houdend met actuele capaciteit en laad- en ontlaadgrenzen.

Benodigde en economisch gekozen reserve worden apart getoond. Een lagere doel-SoC verlaagt de berekende behoefte niet. Veiligheid, technische grenzen en de prijsblokkering uit doelstelling 10 gaan voor op huisondersteuning. Bij uitsluitend prijsuitval geldt de terugval uit doelstellingen 10 en 16.

Een economisch lagere reserve vereist vergelijking van haalbare plannen onder dezelfde bedrijfsregels, met verwachte meerkosten en gekozen alternatief. Voorziene en feitelijke tekorten, onzekere dekking en blokkeringen worden gemeld met oorzaak, periode, benodigde en beschikbare kWh en verwacht tekort. De melding onderscheidt onvoldoende energie, een prijs- of veiligheidsblokkering en een economische keuze. Bij onbekende prijs is economisch voordeel onbewezen.

De afwijking blijft zichtbaar in de EMS-status en als blijvende Home Assistant-melding. Nieuwe of inhoudelijk gewijzigde afwijkingen en herstel worden actief gemeld. Een ongewijzigde afwijking blijft zichtbaar zolang zij bestaat.

**Extra regels**

- Bereken per tijdvak hoeveel energie nodig is tot de volgende haalbare laadkans.

**Controle.** Test voldoende energie, een onderbouwd goedkoper plan met lagere reserve, tegenvallende zon, extra grootverbruik en beperkte laadcapaciteit. Toets bekende negatieve en onbekende prijzen, met en zonder eerdere negatieve prijs voor hetzelfde kwartier. Controleer reactie, oorzaak, kWh, blijvende melding en herstel. Onbekende dekking mag niet als voldoende gelden.

**Stand in deze versie.** Gebouwd. Een economische keuze wordt apart gemeld. Open: beoordeling met echte dagen.

## 10. Negatieve prijs

**Doel.** (a) Het EMS blokkeert iedere batterijontlading bij een negatieve volledige afnameprijs, inclusief energiebelasting, variabele Zonneplan-kosten en btw. (b) Bij onbekende prijs mag huisondersteuning, tenzij de laatst bekende prijs voor hetzelfde kwartier negatief was.

**Toelichting.** De volledige prijs per kWh volgt doelstellingen 2 en 3. Belasting, opslag en btw tellen eenmaal mee; vaste periodekosten blijven apart. De grens is strikt lager dan €0,00/kWh, zonder afronding. Bij nul gelden de overige regels.

Een opgeslagen tarief blijft bruikbaar voor zijn leveringstijdvak als het volledig, inhoudelijk geldig en aan het juiste tariefmodel gekoppeld is. Internetuitval of een mislukte verversing maakt het niet vanzelf ongeldig. Bij onbekende prijs geldt de laatst bekende volledige afnameprijs voor exact hetzelfde kwartier. Was die negatief, dan blijft de blokkering tot het kwartier eindigt of een nieuwe geldige niet-negatieve prijs voor dat kwartier binnenkomt.

Deze informatie blijft bij herstart behouden. Andere kwartieren bepalen deze blokkering niet. Terugval bij onbekende prijs ondersteunt uitsluitend het actuele gemeten woningtekort. Noodzakelijke metingen, regelrechten en beveiligingen moeten geldig zijn.

BMS-, fase- en vermogensgrenzen, de SoC-grenzen uit doelstelling 12 en het verbod op batterij-export blijven gelden voor planner, regelaar en handbediening. De status toont prijs, tijdvak en blokkering of 'Prijs onbekend - huisondersteuning als terugval'. Economisch voordeel is onbewezen; de prijs kan achteraf negatief blijken. Uitval, terugval en herstel worden gemeld.

Overschotladen blijft gelden. Extra netladen vereist onderbouwing volgens doelstellingen 1 en 6. Werkelijke ontlading wordt gecontroleerd.

**Controle.** Test beide tariefmodellen met -0,01, 0,00 en 0,01 euro/kWh en negatieve beurs- of terugleverprijzen bij positieve afnameprijs. Toets toekomstige negatieve prijzen, internetuitval, opgeslagen tarieven, onbekende prijzen met en zonder eerdere negatieve prijs voor hetzelfde kwartier, prijscorrectie, kwartierovergang en herstart. Controleer eenmalige prijsopbouw, blokkering, huisondersteuning, geldige metingen, meldingen en werkelijk vermogen.

**Stand in deze versie.** Gebouwd. De laatst bekende prijs per kwartier blijft bewaard, ook na een herstart. Open: de werkelijke reactietijd.

## 11. Vermogen en fasen

**Doel.** Het EMS mag de batterij met maximaal 9.000 W laden of ontladen wanneer dit door de overige doelstellingen wordt gerechtvaardigd. Daarbij blijven de stroom per fase van de 3 × 25 A-aansluiting, de actuele BMS-grenzen en alle overige veiligheids- en technische grenzen binnen hun toegestane waarden.

**Toelichting.** De 9.000 W geldt voor het totale batterijvermogen per richting, gemeten aan de batterijzijde (DC). Voor de fasebewaking rekent het EMS dit om naar de AC-zijde, met omzettingsverliezen en de werkelijke vermogensverdeling van de omvormer. Het EMS bewaakt de werkelijke stroom per fase bij het netaansluitpunt in beide richtingen. Huisverbruik en actuele opwek tellen mee.

De meest beperkende fase bepaalt de ruimte voor batterijbedrijf; alleen het totale netvermogen bewaken is onvoldoende. Laad- en ontlaadgrenzen van het BMS worden afzonderlijk gevolgd, met actuele batterijspanning, temperatuur en laadstatus. Ook omvormer- en installatiegrenzen gelden. De strengste toepasselijke beperking bepaalt het toegestane vermogen, dat lager kan zijn dan 9.000 W.

Het EMS legt meetvertraging en een passende regelmarge onder 25 A vast. Zonder betrouwbare fasegegevens en actuele grenswaarden worden uitsluitend aantoonbaar veilige opdrachten toegestaan. Het EMS meldt een overschrijding die het met toegestane batterijacties niet kan verhelpen. Doelstellingen 5 en 6 bepalen laden; huisvraag en doelstellingen 8 en 10 begrenzen ontladen.

Het plafond verplicht niet tot maximaal vermogen. De status toont gevraagd, toegestaan en werkelijk vermogen met de beperkende reden. Veiligheid en noodstop blijven leidend.

**Controle.** Test beide richtingen bij voldoende ruimte, een plotselinge grootverbruiker, ongelijke fasebelasting en een dalende BMS-limiet. Toets ontbrekende fasegegevens, conversieverliezen, noodstop en ontlaadblokkades. Leg batterijvermogen, fasestromen en geldende limieten gelijktijdig vast. Verifieer dat 9.000 W en de ingestelde fasegrenzen worden gerespecteerd en dat begrenzing tijdig plaatsvindt.

**Stand in deze versie.** Instelbaar: hoogste vermogen en zekering per fase. De werkgrens is 95% van de zekering. Een plotselinge last kan een fase in het model hoogstens 18 seconden per keer boven 25 A brengen. De temperatuur is die van de omvormer, niet van de batterijcellen.

## 12. Laadstand

**Doel.** Het EMS houdt de batterij-SoC tussen 10% en 95%. Deze onder- en bovengrens zijn bindend voor planning en regeling. Strengere veiligheids-, BMS- en technische grenzen blijven voorgaan.

**Toelichting.** De grenzen zijn inclusief. Bij een SoC van 10% of lager zijn ontlaadopdrachten geblokkeerd; bij 95% of hoger zijn laadopdrachten geblokkeerd. Prijsvoordeel, huisondersteuning en handmatige EMS-opdrachten mogen deze grenzen niet verruimen. De maximale laadstatus voor overschotladen uit doelstelling 5 wordt hiermee 95%.

Ook aanvullend netladen blijft binnen deze grens. De economische uitzondering uit doelstelling 9 geeft geen toestemming om onder 10% te ontladen. Alleen energie boven de geldende ondergrens telt als beschikbaar voor huisondersteuning. Het EMS combineert 10% en 95% met de actuele grenzen van batterij, BMS en omvormer.

Een hogere minimumgrens of lagere maximumgrens verkleint het bedrijfsvenster. Bij onverenigbare grenzen worden vermogensopdrachten geblokkeerd en wordt de oorzaak gemeld. Onafhankelijke beveiligingen blijven actief. De regeling vermindert het vermogen tijdig bij het naderen van een grens, rekening houdend met meet- en regelvertraging.

Stopmarges en hysterese liggen binnen het toegestane venster. Zonder geldige, actuele SoC-terugmelding worden reguliere laad- en ontlaadopdrachten geblokkeerd. Een gemeten SoC buiten het venster wordt als afwijking gemeld, ook wanneer de oorzaak buiten de EMS-regeling ligt. Het EMS voorkomt verdere overschrijding en beoordeelt herstel binnen de overige regels.

Werkelijke SoC en terugmelding bepalen of herstel is bevestigd.

**Extra regels**

- Bij een gemelde laadstand van 10% of lager laadt het EMS direct bij tot 11%, zo nodig uit het net, binnen niveau 1 en 2 van doelstelling 4.
- Gebruik dezelfde bruikbare capaciteit in voorspelling, regeling en evaluatie.

**Controle.** Toets SoC-waarden net onder, op en boven 10% en 95%. Simuleer overschotladen, voordelig netladen, huisvraag en handmatige opdrachten bij de grenzen. Controleer tijdig afregelen, hysterese, strengere BMS-grenzen, ontbrekende SoC-metingen en herstelmeldingen. Vergelijk opdrachten met werkelijk batterijvermogen en SoC; een ingestelde grens alleen geldt niet als bewijs.

**Stand in deze versie.** Instelbaar, alleen binnen 10 en 95%. Ontladen stopt 1% boven de ondergrens en start vanaf 2% erboven. Bijladen kan uit worden gezet. **Niet gehaald in het ongunstigste geval:** in het model zakt de laadstand in rust tot 9,989%.

## 13. Prijzen van morgen

**Doel.** Het EMS betrekt de geldige afname- en terugleverprijzen van morgen bij de planning zodra deze beschikbaar zijn. Nieuwe of gewijzigde prijsgegevens leiden automatisch tot herplanning.

**Toelichting.** De planningshorizon omvat de resterende tijdvakken van vandaag en de beschikbare tijdvakken van morgen. Een vaste afkapgrens mag geldige morgenprijzen niet buiten de vergelijking houden. Nu laden en wachten worden vergeleken volgens doelstelling 1, met de verwachte huisvraag en zonnestroom. Ontvangst van nieuwe of gecorrigeerde prijzen activeert na validatie een herberekening, zonder te wachten op middernacht of een vast dagelijks moment.

Afname en teruglevering blijven afzonderlijke reeksen volgens doelstelling 2; per leveringstijdvak geldt het tariefmodel uit doelstelling 3. Zolang morgenprijzen ontbreken, blijven zij expliciet onbekend. Zij worden niet als nulprijs of als herhaling van vandaag ingeboekt. Eventuele schattingen zijn herkenbaar en worden bij ontvangst door geldige prijzen vervangen.

Onzekerheid in huisondersteuning wordt volgens doelstelling 9 gemeld. Geldige delen van een gedeeltelijke reeks tellen mee; ontbrekende tijdvakken blijven zichtbaar. Het EMS controleert leverdatum, begin- en eindtijd, eenheden en prijscomponenten. Vandaag en morgen volgen Europe/Amsterdam, ook bij zomer- en wintertijd.

Bewaarde prijzen worden alleen voor hun eigen geldige leveringstijdvak gebruikt. De herplanning blijft gebonden aan veiligheid, overschotladen en alle overige bedrijfsregels, waaronder de SoC-grenzen uit doelstelling 12. De EMS-status toont de planperiode, prijsdekking en laatste prijsverwerking. Een toekomstige negatieve prijs blokkeert de huidige ontlading niet op zichzelf; doelstelling 10 geldt per leveringstijdvak.

**Controle.** Test ontbrekende, gedeeltelijke, volledige en gecorrigeerde morgenprijzen. Vergelijk lagere morgenprijzen bij voldoende en onvoldoende dekking tot het laadmoment. Toets een late prijsupdate, middernacht, zomer- en wintertijd en een planning over 2026/2027. Leg ontvangst en herberekening vast; controleer de gebruikte prijsreeks, onbekende tijdvakken en geldende bedrijfsregels.

**Stand in deze versie.** Gebouwd. Een gat in de prijzen blijft zichtbaar en latere prijzen tellen mee. Ook zomer- en wintertijd zijn getoetst.

## 14. Zon

**Doel.** Het EMS gebruikt Solcast voor de verwachte PV-productie en past zo nodig een begrensde, onderbouwde correctie toe op basis van gemeten afwijkingen. De onzekerheid blijft onderdeel van de planning.

**Toelichting.** Gebruik de recentste geldige voorspelling voor resterend vandaag en morgen, volgens doelstelling 13. Reeds geproduceerde energie geldt niet als toekomstige opwek. Nieuwe voorspellingen of relevante afwijkingen leiden tot herplanning van reserve en laadmomenten. Vergelijk vooraf opgeslagen voorspellingen met de PV-productiemeter voor dezelfde installatie en verstreken tijdvakken.

Leg uitgiftetijd en voorspeltermijn vast. Gebruik dezelfde AC-basis en eenheden en reken vermogen correct om naar energie per tijdvak. Leer geleidelijk uit voldoende geldige daglichtmetingen. Leg methode, meetperiode, datadekking en correctiegrenzen vast.

Vermijd deling door vrijwel nul en dubbele correctie. Een dagafwijking wordt niet automatisch volledig op morgen toegepast. Verwerk meetuitval, storingen en productiebegrenzing afzonderlijk, met hun effect op beschikbare productie. Bij ontbrekende of verouderde voorspellingen geldt een zichtbare conservatieve terugval.

Onzekerheid telt mee bij huisondersteuning; onzekere dekking wordt volgens doelstelling 9 gemeld. Toon oorspronkelijke en gecorrigeerde verwachting, correctie, meetdekking en ouderdom. Toets verbetering op latere tijdvakken. Bij verslechtering wordt de correctie teruggenomen of opnieuw onderbouwd.

Alle eerdere bedrijfsregels blijven gelden.

**Extra regels**

- Maak scenario’s voor lage, verwachte en hoge opwek. Gebruik alleen gegevens die op dat moment al beschikbaar waren.

**Controle.** Test over- en onderschatting, bewolking, weinig productie, meetuitval en omvormerstoring. Controleer tijdvakken, eenheden, ontbrekende Solcast-data en eenmalige correctie. Vergelijk voorspelfouten buiten de leerperiode, afzonderlijk voor vandaag en morgen. Controleer herplanning, reserve, laadkeuze en meldingen.

**Stand in deze versie.** Gebouwd. De correctie begint pas na 14 geldige dagen. De kansen van de scenario's zijn proefwaarden.

## 15. Rustig schakelen

**Doel.** Het EMS voorkomt onnodig starten, stoppen en wisselen tussen laden en ontladen met instelbare bevestigingstijden, hysterese en omschakelregels. Het vermogen blijft de actuele behoefte volgen. Wachttijden mogen harde bedrijfsregels niet vertragen of blokkeren.

**Toelichting.** Start- en eindtijden van gepland netladen volgen het actuele prijs- en energieplan. Bevestigingstijden en hysterese filteren losse meetpieken en beperken onnodige moduswisselingen. Geldig overschotladen volgens doelstelling 5 mag niet door een gewone wachttijd worden geblokkeerd. Een minimale aan- of uitduur geldt alleen zolang de huidige actie toegestaan en nodig blijft.

De vermogensregeling blijft actief: bij veranderend overschot of huisverbruik wordt het vermogen bijgesteld. Een timer verplicht niet tot ongewenst netladen of ontladen. Noodstop, veiligheids- en technische grenzen, de SoC-grenzen uit doelstelling 12, het verbod op batterij-export en de ontlaadblokkering bij negatieve afnameprijzen gaan voor op wachttijden. Vereiste begrenzing of stop wordt niet uitgesteld tot een timer afloopt.

Bij een richtingswissel beëindigt het EMS eerst de lopende opdracht en bevestigt dit met actuele terugmelding voordat de tegengestelde richting start. Zonder bevestiging volgt geen omschakeling; een overschreden bevestigingstijd wordt gemeld. Regels voor veilige stop en herstart blijven gelden. Exacte tijden, hysterese en bevestigingsgrenzen worden vastgelegd op basis van meetfrequentie, geteste reactietijd en toepasselijke fabrikantvoorschriften.

Deze waarden zijn nog vast te stellen. De status toont de actieve wachttijd, resterende duur en reden van wachten of onderbreken.

**Extra regels**

- Reken extra starts alleen als kosten mee als die kosten meetbaar zijn.

**Controle.** Test meetruis rond een schakeldrempel, korte en aanhoudende vraag, wegvallend overschot en huisverbruik, richtingswissels en ontbrekende terugmelding. Laat tijdens een wachttijd een harde grens of negatieve afnameprijs ingaan. Controleer tijdregistratie, werkelijk vermogen, tijdige stop, meldingen en veilige herstart.

**Stand in deze versie.** Gebouwd. Een richtingswissel volgt pas na een gemeten nul. De tijden zijn proefwaarden.

## 16. Uitval

**Doel.** (a) Het EMS heeft vastgelegd en getest gedrag bij ongeldige gegevens, communicatieverlies en uitval van Home Assistant. (b) Laad- en ontlaadopdrachten mogen ook bij uitval van de besturing niet ongecontroleerd actief blijven. (c) Hervatten gebeurt na controle van de actuele toestand.

**Toelichting.** Per storing wordt vastgelegd welke acties geblokkeerd worden en welke veilige regeling beschikbaar blijft. Uitval van prijzen of voorspellingen krijgt een andere terugval dan verlies van een noodzakelijke vermogens- of veiligheidsmeting. Ontbrekende metingen blijven herkenbaar onbekend. De bescherming bij uitval van Home Assistant wordt in de installatie zelf of door onafhankelijke bewaking afgedwongen en getest.

De gekozen terugvalstand van de omvormer wordt expliciet vastgelegd, met het effect op doelstellingen 5, 8 en 10: een autonome zelfverbruiksstand kan bij een negatieve afnameprijs ontladen. Wijkt de terugval van een bedrijfsregel af, dan geldt dit als vastgelegde, beperkte afwijking met bekende duur. Ook netuitval en het herstel daarna (herstart van omvormer, BMS en communicatie) vallen onder dit gedrag. Een enkele uitblijvende registerrespons leidt eerst tot een begrensde herhaling volgens doelstelling 20 en pas daarna tot de vastgelegde foutreactie.

Na een zuivere communicatiefout keert het EMS terug naar de laatst bevestigde bedrijfsstand zodra nul en vrijgave zijn bevestigd en de batterij- en BMS-controles slagen. Ondersteuning voor opdrachtverval of een veilige terugval wordt voor de geïnstalleerde omvormer en firmware aangetoond. Na opstart, herladen of herstel controleert het EMS actuele metingen, grenzen, regelrechten en werkelijke opdrachtstatus. Oude opdrachten worden niet blind hervat; een prijsplan moet nog geldig zijn.

De laatst bekende prijs per kwartier blijft bewaard. Een nog geldende prijsblokkering voor het lopende kwartier blijft actief volgens doelstelling 10. Een vergrendelde noodstop blijft bij herstart behouden volgens doelstelling 4. Wachttijden worden opnieuw beoordeeld; een geresette timer mag geen ongeoorloofde start of voortzetting veroorzaken.

Bij uitsluitend prijsuitval mag lokale huisondersteuning volgens doelstelling 10, met geldige noodzakelijke metingen en beveiligingen. Opgeslagen geldige kwartierprijzen blijven bruikbaar. Voor toekomstige prijzen en prognoses gelden doelstellingen 13 en 14. Uitval, terugval en herstel worden gemeld.

**Controle.** Simuleer verlies van P1, Modbus, internet, Home Assistant en netspanning (met herstel van omvormer en BMS) tijdens laden en ontladen. Controleer onafhankelijke terugval en opdrachtverval. Test opgeslagen en onbekende prijzen, met en zonder eerdere negatieve prijs voor hetzelfde kwartier. Toets behoud van blokkeringen bij herstart, kwartierovergang, herstel, oude opdrachten, ontbrekende veiligheidsmetingen, noodstop en timers.

**Stand in deze versie.** Elke bron heeft een eigen reactie. Stopt Home Assistant normaal, dan gaan beide richtingen uit. Valt het hard uit, dan loopt een opdracht nog door tot de omvormer haar laat vervallen: hoogstens 323 seconden bij de ene omvormer waaraan dit is gemeten. Netuitval is niet getoetst.

## 17. Eén regelaar

**Doel.** Precies één bevoegde regeling geeft operationele batterijopdrachten. Overdracht tussen automatisch bedrijf, handbediening en buiten bedrijf is expliciet, exclusief en zichtbaar. Veiligheids- en BMS-beveiligingen blijven onafhankelijk actief.

**Toelichting.** Het EMS houdt bij wie de batterij mag aansturen. Oude automatiseringen, parallelle controllers en externe bedieningsroutes mogen geen tegenstrijdige opdrachten geven. Alle relevante instellingen voor laden en ontladen vallen onder dezelfde afspraak. Overdracht beëindigt of verwerpt oude opdrachten, controleert de werkelijke toestand en geeft daarna de nieuwe regeling vrij.

Gelijktijdige aanvragen worden afgehandeld zonder dat de laatst geschreven waarde stilzwijgend voorrang krijgt. Handbediening heeft een vastgelegde duur of eindvoorwaarde en een duidelijke terugkeerprocedure. Zij verruimt geen harde grens of bedrijfsregel, ook het verplichte overschotladen uit doelstelling 5 niet. Het EMS neemt pas weer over na bevestigde beëindiging en herbeoordeling van de toestand.

Het gedrag van eigen omvormerregelingen wordt meegenomen in de overdracht. EMS uit betekent niet vanzelf dat batterijvermogen nul is. De gekozen toestand en eventuele autonome regeling worden via terugmelding gecontroleerd. Alleen bevoegde gebruikers of processen mogen regelrechten en instellingen wijzigen.

De status toont de actieve regelaar, bedrijfsstand en overdrachtsreden. Wisselingen en geweigerde conflicterende opdrachten worden vastgelegd.

**Extra regels**

- Een planner die alleen meerekent, krijgt geen schrijfrechten.

**Controle.** Laat twee regelingen gelijktijdig starten en test een achtergebleven oude opdracht. Controleer overdracht naar handbediening en terug, het einde van handbediening, herstart en een autonome omvormerreactie. Verifieer dat veiligheidsgrenzen actief blijven en dat conflicten zichtbaar worden afgehandeld.

**Stand in deze versie.** Het EMS stuurt niet zolang een andere regeling aan staat die je hebt gekozen. Handbediening heeft altijd een eindtijd. Regelingen die je niet kiest, ziet het EMS niet.

## 18. Meetkwaliteit

**Doel.** Het EMS gebruikt centraal vastgelegde regels voor meetkwaliteit, geldigheid en energiebalans. Beslissingen steunen op voldoende actuele, onderling passende gegevens met eenduidige eenheden, meetpunten en tekenrichtingen.

**Toelichting.** Per bron worden functie, meetpunt, eenheid, tekenrichting, nauwkeurigheid, meetinterval en maximale meetouderdom vastgelegd. Geldigheid van een toekomstig prijs- of prognosetijdvak wordt onderscheiden van de versheid van een actuele vermogensmeting. Meetversheid volgt uit een betrouwbaar meetmoment of aantoonbare verversing. Een ongewijzigde waarde is niet automatisch oud of vers.

Tijdverschillen tussen samen gebruikte bronnen blijven binnen de vastgelegde tolerantie. Huisverbruik wordt uit samenhangende net-, PV- en batterijstromen op één AC-basis bepaald, met passende omzettingsverliezen. Netladen wordt niet als huisverbruik geleerd. Energiestromen worden eenmaal geteld.

Per-fasemetingen, totale vermogens en energie over tijdvakken worden op plausibiliteit gecontroleerd. Meetgaten, tellerresets en onverklaarde balansverschillen worden herkenbaar verwerkt. Onbekende waarden worden niet ongemerkt nul of een oude geldige waarde. Bij onvoldoende kwaliteit wordt alleen aantoonbaar veilige regeling toegestaan volgens doelstelling 16.

De status toont de betrokken bron, meetdekking en reden. Grenzen en uitzonderingen worden in het parameterregister onderbouwd.

**Extra regels**

- Sluit ongeldige perioden uit van de beoordeling en toon ze.

**Controle.** Test W tegenover kW, omgekeerde tekens, tijdverschillen, tellerresets, meetgaten en een vastgelopen bron. Onderscheid een geldig ongewijzigd signaal van een mislukte verversing. Reken energiebalans en huisverbruik handmatig na bij PV-laden, netladen en ontladen.

**Stand in deze versie.** Gebouwd. Onbekend wordt nooit nul. De grenzen voor ouderdom en tijdverschil zijn proefwaarden.

## 19. Verbruiksprofiel

**Doel.** Het EMS leert een tijdgebonden verbruiksprofiel voor de woning en vergelijkt de verwachte huisvraag met het werkelijke verbruik. Het stelt de prognose onderbouwd bij en houdt de onzekerheid zichtbaar.

**Toelichting.** De leerdata gebruiken huisverbruik volgens doelstelling 18. Batterijladen, teruglevering en batterijontlading worden correct uit de meetbalans verwerkt. Eerder opgeslagen voorspellingen blijven beschikbaar voor vergelijking met latere werkelijkheid. Het profiel houdt waar betrouwbare gegevens bestaan rekening met tijdstip, dagtype, seizoens- en weersinvloed en veranderend gebruik.

Geplande of actuele grootverbruikers worden volgens doelstelling 7 toegevoegd zonder dubbeltelling met het basisprofiel. De methode, leerperiode, benodigde meetdekking en foutmaat worden vastgelegd. Bij weinig of ongeschikte leerdata gebruikt het EMS een herkenbare terugval. Het presenteert een onzekere prognose niet als zekere dekking.

Nieuwe informatie en relevante afwijkingen leiden tot herplanning van reserve en laadmomenten. De regeling reageert direct op werkelijk veranderende belasting binnen de bestaande bedrijfsregels; zij wacht niet op voldoende nieuwe leerdagen. Verbetering wordt getoetst op latere tijdvakken buiten de leerperiode en vergeleken met een eenvoudige referentie. Een verslechterende correctie wordt herzien.

Modelversie, verwachte energie en onzekerheid blijven herleidbaar.

**Extra regels**

- Combineer vraag en zon in realistische scenario’s. Gebruik geen latere metingen voor een eerdere beslissing.

**Controle.** Toets werkdagen, weekenden, langdurige verwarming en veranderend gebruik. Test weinig leerdata, ontbrekende apparaatmetingen en onverwachte grootverbruikers. Vergelijk voorspellingen met latere werkelijkheid buiten de leerperiode en controleer dat netladen en apparaatverbruik niet dubbel in het profiel terechtkomen.

**Stand in deze versie.** Gebouwd, met een foutmaat tegenover een eenvoudige referentie. Het leert pas in je eigen woning.

## 20. Bewaking

**Doel.** (a) Belangrijke EMS-beslissingen en afwijkingen zijn actueel zichtbaar en achteraf verklaarbaar. (b) Het EMS bewaakt of opdrachten werkelijk worden uitgevoerd. (c) Het EMS meldt storingen en herstel met voldoende context.

**Toelichting.** Het centrale logboek verbindt tijdstip, bedrijfsstand, actieve regelaar, meetgegevens, prijs- en prognoseversie, gekozen plan, grenswaarden en beslisreden. De bewaartermijn en meetdekking worden vastgelegd. Geheime toegangsgegevens worden niet gelogd. Gevraagd, toegestaan, ingesteld en werkelijk vermogen worden onderscheiden.

Een geaccepteerde instelling bewijst geen uitvoering. Terugmelding en werkelijke energiestromen worden binnen vastgelegde tijden en toleranties gecontroleerd. Bij ontbrekende bevestiging of afwijkend vermogen volgt een begrensde reactie volgens doelstelling 16. Onbeperkt opnieuw sturen is niet toegestaan; een begrensde herhaling van dezelfde opdracht of meting bij uitblijvend antwoord (vastgelegd aantal pogingen, met per poging opnieuw alle controles) is toegestaan.

Het logboek toont welke grens, blokkering of storing de uitvoering bepaalt. Meldingen vermelden oorzaak, tijdvak, gevolg en genomen actie. Nieuwe of gewijzigde afwijkingen en herstel worden gemeld; een actieve kritieke afwijking blijft zichtbaar. Meldgedrag en een route bij uitval van Home Assistant worden vastgelegd.

De weergave onderscheidt verwachting, opdracht, meting en bewezen toestand. De bewaking zelf wordt op werking gecontroleerd. Registratie en meldingen blijven binnen de afgesproken belasting en herhalingsgrenzen.

**Extra regels**

- Bij gepland netladen is het aantal herhalingen niet begrensd zolang het plan geldig en voordelig is en geen grens van niveau 1 of 2 geldt. Een mislukte poging wordt gemeld.
- Voor andere opdrachten mag na een pauze een nieuwe, weer begrensde reeks pogingen beginnen.
- Bewaar per belangrijke beslissing ook het alternatief en het verwachte verschil.

**Controle.** Simuleer een geweigerde opdracht, een juiste instelling zonder verwacht vermogen, vertraagde terugmelding en een verlopen plan. Controleer herleidbaarheid, foutreactie, blijvende storingsstatus, herstel en werking van het meldkanaal. Test ook uitval van de besturing en begrensde herhaling van meldingen.

**Stand in deze versie.** Gebouwd. Vijf herhalingen en daarna 300 seconden pauze zijn proefwaarden. Een melding als Home Assistant zelf uitvalt ontbreekt.

## 21. Rapportage

**Doel.** Het EMS rapporteert periodiek de energiestromen, kosten en prestaties en beoordeelt daarmee doelstelling 1. Verwachte resultaten, metingen en op metingen berekende besparing worden duidelijk onderscheiden.

**Toelichting.** Een referentie zonder batterij gebruikt dezelfde huisvraag, PV-productie, tarieven en afrekenregels. Vergelijking met een andere EMS-strategie gebruikt dezelfde batterij en bedrijfsgrenzen. De gekozen referentie en aannames worden vastgelegd. De kostenvergelijking verwerkt afname, teruglevering, verliezen, het toepasselijke tariefmodel en proportionele extra slijtage.

Begin- en eindlading zijn gelijkwaardig of worden met een expliciete restwaarde gecorrigeerd. Voordelen worden niet dubbel geteld. Berekeningen op basis van meetgegevens blijven herkenbaar als berekeningen. Meetgaten en onbekende prijs- of energiedelen worden zichtbaar gemaakt; zij leveren geen onbewezen besparing op.

Een uitkomst krijgt een passende onzekerheid of de status onvolledig. Rapportage toont minimaal netafname, teruglevering, batterijgebruik, verliezen, huisverbruik en kosten over dezelfde periode. Herkomst van batterijenergie en zelfvoorziening worden alleen als gemeten gepresenteerd wanneer dit aantoonbaar is; anders als schatting. Afrekeningen en jaarregels worden betrokken zodra beschikbaar.

Afwijkingen tussen verwacht voordeel en berekende uitkomst leiden tot onderzoek en eventuele modelbijstelling.

**Extra regels**

- Toon drie bedragen apart: de energierekening, de berekende besparing ten opzichte van dezelfde woning zonder batterij, en de modelkosten met slijtage en eindwaarde.
- Controleer de registratie op vier punten: netmeter tegenover geregistreerde energie, geregistreerde tegenover financieel geboekte energie, afgewezen boekingen met oorzaak, en ontbrekende prijzen.

**Controle.** Reken enkele volledige perioden handmatig na, met PV-laden, netladen, ontbrekende gegevens en verschillende eindlading. Toets de modellen voor 2026 en vanaf 2027. Controleer referentie, restwaarde, verliezen, eenmalige verwerking van voordelen en herkenbare onzekerheid.

**Stand in deze versie.** Gebouwd. Een maand krijgt pas een oordeel als zij voorbij is en minstens 98% is gemeten. Open: controle met een factuur.

## 22. Vrijgave

**Doel.** Nieuwe EMS-versies en gewijzigde instellingen worden aantoonbaar getoetst voordat zij volledig mogen aansturen. Acceptatiecriteria, versies en herstelprocedure worden vastgelegd; terugkeer naar een geteste configuratie is mogelijk.

**Toelichting.** Per doelstelling worden vooraf scenario, verwachte uitkomst, meetmethode en acceptatiegrenzen bepaald. Ook combinaties, onuitvoerbare plannen, gegevensuitval, prijswissels en herstart worden getest. Onopgeloste afwijkingen van harde bedrijfsregels blokkeren vrijgave. Toetsing begint met berekeningen en vastgelegde meetreeksen.

Na plaatsing geeft een nieuwe versie nog geen opdrachten; eerst worden metingen, prijzen en plan gecontroleerd. Daarna volgen korte proeven onder toezicht op de werkelijke installatie. Pas als die zijn geslaagd, mag de versie volledig aansturen. Versies van regeling, planner, parameters, gegevensmodel en relevante firmware blijven herleidbaar.

Een wijziging krijgt een omschrijving, toetsbewijs en uitkomst. De regel- en rekenbelasting blijven binnen vastgelegde grenzen zodat tijdige regeling beschikbaar blijft. Een herstelbare reservekopie omvat configuratie, benodigde instellingen en relevante leerdata. Terugzetten wordt geoefend.

Oude uitvoeropdrachten worden daarbij niet blind hervat; actuele toestand en veilige herstart volgen doelstellingen 16 en 17. De vrijgave vermeldt geteste versie, instellingen, bewijs, beperkingen, beoordelaar en datum. Werkende wijzigings- en herstelprocedures worden periodiek gecontroleerd. Afwijkingen na vrijgave blijven aanleiding voor begrenzing, herstel of terugzetten.

**Extra regels**

- Een nieuwe versie wordt alleen vrijgegeven als een herhaalbare vergelijking onder gelijke omstandigheden aantoont dat de verwachte kosten niet hoger zijn dan die van de vorige versie. Is lagere kosten het doel, dan haalt het voordeel minstens de vooraf afgesproken grens.
- Een functionele verbetering met gelijke kosten mag worden vrijgegeven.
- Voor noodzakelijk herstel van een aangetoonde veiligheidsfout, een overschreden technische grens of een rekenfout vervalt alleen de financiële eis.
- Nul overtredingen van harde bedrijfsregels in plan en opdracht, en een geteste terugval is beschikbaar.

**Controle.** Doorloop een volledige proefvrijgave met een foutscenario en een geblokkeerde vrijgave. Controleer dat een geplaatste versie geen opdrachten geeft zolang sturen niet is aangezet. Test terugzetten en veilige herstart met een oude opdracht en noodstop. Verifieer bewijs, versieherleidbaarheid en afgesproken reactie- en belastingsgrenzen.

**Stand in deze versie.** Na installatie staat sturen uit. Zolang dat zo is, rekent een denkbeeldige batterij mee. Open: alle proeven met een echte omvormer voor deze versie.
