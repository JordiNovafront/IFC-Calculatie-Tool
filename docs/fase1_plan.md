# Plan fase 1 – IFC importeren, bekijken en meten

Status: **akkoord (Jordi, 03-12-2026)**, beslissingen 1 t/m 4: ja.

Doel (uit het stappenplan): na fase 1 kun je een IFC-bestand openen, door het model draaien,
elementen aanklikken en per element m² en m³ zien. Klopt het inlezen niet, dan klopt niets daarna.

## 1. Opbouw

```
browser (localhost:8000)                         backend (Python, lokaal)
┌──────────────────────────────┐   HTTP/JSON    ┌───────────────────────────────────┐
│ Vite + TypeScript             │ ─────────────▶ │ FastAPI                           │
│ That Open Engine (3D, meten)  │                │ ifc/inlezen.py   elementen, rapport│
│ modelboom, paneel, rapport    │ ◀───────────── │ ifc/maten.py     rekenregels (NL)  │
└──────────────────────────────┘                │ ifc/base_quantities.py vergelijking│
                                                 └───────────────────────────────────┘
```

- **Backend rekent, frontend toont.** Alle m²/m³ komen uit IfcOpenShell 0.8.5 (backend). De viewer
  gebruikt That Open Engine alleen om te tonen, te selecteren en vrij te meten.
- Eén startcommando: de backend serveert ook de gebouwde frontend. Bastiaan opent `http://localhost:8000`.
- **Alles lokaal**: web-ifc (WASM) en de fragments-worker worden meegebundeld, niet van een CDN
  geladen. Een browsertest controleert dat er geen verzoeken buiten localhost zijn.
- Het geüploade IFC wordt als kopie bewaard in `projecten/<naam>/` (staat in `.gitignore`). Het origineel
  wordt nooit gewijzigd. SQLite komt pas in fase 2. In fase 1 worden de rekenresultaten alleen als
  JSON-cache naast de kopie bewaard.

Versies (gecontroleerd op npm, 02-12-2026) worden vastgezet:

| Pakket | Versie |
|---|---|
| `@thatopen/components` | 3.6.0 |
| `@thatopen/components-front` | 3.6.1 |
| `@thatopen/fragments` | 3.6.1 |
| `web-ifc` | 0.0.79 *(uitgevoerd: 0.0.81 was nog geen twee weken oud)* |
| `three` | 0.187.0 (binnen de peer-eis `>=0.182`) |
| Vite | 8.3.8 (TypeScript 6.0.3, Vitest 5.1.0) |
| `@playwright/test` | 1.63.0 (sluit aan op de voorgeïnstalleerde browser) |
| Node | 22 |

Vóór de frontendcode lees ik de That Open-documentatie en -broncode van 3.6 na: IfcLoader,
FragmentsManager, Highlighter en Area/LengthMeasurement.

## 2. Rekenregels per element (backend/app/ifc/maten.py)

Elke rekenregel is een losse functie met een Nederlandse naam en een docstring in gewone taal.

Uitgangspunt van Bastiaan (02-12-2026): **voorlopig overal bruto**, en **netto = bruto min de
opgegeven sparingshoeveelheden**.

- **Bruto** = geometrie zonder sparingen (IfcOpenShell-instelling `disable-opening-subtractions`).
- **Sparingen apart opgegeven**: per sparing in het element worden breedte, hoogte, oppervlak,
  volume in dit element en dagkanten getoond. Er geldt nog geen drempel; die komt in fase 4.
- **Netto** = bruto − som van de sparingen. Ter controle rekent de tool netto ook uit de geometrie
  mét sparingen. Wijken die twee meer dan 1 % af, dan krijgt het element een waarschuwing.

Maten worden gemeten langs de **eigen assen van het element**: wandlengte langs de wand, dikte
dwars erop. Dat is niet hetzelfde als de assen van de wereld, zodat een schuin geplaatste wand
dezelfde uitkomst geeft.

| Functie | Betekenis |
|---|---|
| `volume_bruto`, `volume_netto` | m³ |
| `zijvlak_bruto_1_zijde`, `zijvlak_netto_1_zijde` | grootste verticale vlak van een wand, één zijde |
| `bovenvlak` | horizontaal vlak aan de bovenkant |
| `totaal_oppervlak_bruto`, `totaal_oppervlak_netto` | alle buitenvlakken, netto inclusief dagkanten |
| `lengte`, `hoogte`, `dikte` (`breedte` bij vloer/kolom) | m |

Kozijnen (IfcWindow/IfcDoor) krijgen: aantal (st), breedte, hoogte, oppervlak buitenmaat (m²)
en omtrek buitenmaat (m1).

Proef met IfcOpenShell 0.8.5 op het testmodel (nog geen fase-1-code, alleen een controle vooraf):
de waarden hieronder komen er al uit. De standaardfunctie voor het bovenvlak telt bij een wand
mét sparing ook de bovenkant van de borstwering mee (3,30 in plaats van 3,00). Omdat bruto het
uitgangspunt is, nemen we 3,00.

## 3. Tests (eerst geschreven, daarna de code)

### Stap 1a0 – testmodel uitbreiden met een kozijn (vraag 4 van fase 0)

Een eenvoudig houten kozijn (IfcWindow) in de raamsparing:
- buitenmaat 1,00 × 1,50 m, gelijk aan de sparing;
- kozijnhout 67 × 114 mm, rondom, zonder glas en zonder tussenstijl;
- verbonden met de sparing (IfcRelFillsElement); materiaal "Hout meranti", type "Houten kozijn 67x114".

Het wordt gemaakt voor zowel IFC4 als IFC2x3, met een vaste GlobalId in `verwacht.json`.

Verwacht:
- de wand blijft 9,00 / 8,55 m³;
- het kozijn: 1 st, 1,00 × 1,50 m, oppervlak 1,50 m², omtrek 5,00 m1,
  houtvolume (1,50 − 0,866 × 1,366) × 0,114 = 0,036 m³.

Daarna worden aangepast: de tests van fase 0 (5 elementen + 1 sparing), de handberekening en de
overzichtspagina (met het kozijn in de tekening).

### Verwachte waarden testmodel (komen in `tests/verwacht.json` → `fase_1`), tolerantie 1 %

| Element | Volume bruto / netto | Zijvlak 1 zijde bruto / netto | Bovenvlak | Totaal opp. bruto / netto | L × H × D |
|---|---|---|---|---|---|
| Betonwand | 9,00 / 8,55 m³ | 30,00 / 28,50 m² | 3,00 m² | 67,80 / 66,30 m² | 10,00 × 3,00 × 0,30 |
| ↳ opgegeven sparing | 0,45 m³ | 1,50 m² | – | dagkanten 1,50 m² | 1,00 × 1,50 |
| Houten kozijn | hout 0,036 m³ | buitenmaat 1,50 m² | – | omtrek 5,00 m1 | 1 st |
| Betonvloer | 20,00 / 20,00 | kant 9,00 (omtrek 36,00 m1) | 80,00 | 169,00 / 169,00 | 10,00 × 8,00 × 0,25 |
| Betonkolom | 0,48 / 0,48 | rondom 4,80 | 0,16 | 5,12 / 5,12 | 0,40 × 0,40 × 3,00 |
| Kalkzandsteenwand | 1,35 / 1,35 | 13,50 / 13,50 | 0,50 | 28,54 / 28,54 | 5,00 × 2,70 × 0,10 |

Controle netto totaal oppervlak betonwand: 67,80 − 2 × 1,50 (gat) + 1,50 (dagkanten) = 66,30.

### Backend (pytest)

1. **Inlezen**: IFC4 en IFC2x3 laden zonder fouten. Het resultaat is 4 elementen met de juiste klasse,
   naam, type, materiaal en verdieping. De sparing is geen los element.
2. **Maten**: de tabel hierboven, voor beide schema's.
3. **Gedraaide wand**: een extra testbestand (`tests/testmodel/testmodel_gedraaid_ifc4.ifc`) met
   dezelfde betonwand onder 30°. Verwacht: dezelfde waarden als de rechte wand. Het testmodel van
   fase 0 blijft ongewijzigd.
4. **Base quantities**: op het testmodel is de afwijking 0 %. Een tijdelijke kopie met een
   aangepaste NetVolume (+5 %) toont 5,0 % afwijking. Ontbreken de base quantities, dan staat er
   "niet in IFC" en volgt geen fout. De koppeling tussen IFC-namen en onze maten (NetVolume →
   volume_netto, enz.) staat in `config/ifc_hoeveelheden.yaml`, niet in de code.
5. **Importrapport**: telt per klasse (IfcWall 2, IfcSlab 1, IfcColumn 1). Op het testmodel zijn de
   lijsten "zonder geometrie / materiaal / verdieping" leeg. Een tijdelijk "rommelmodel" heeft een
   element zonder materiaal, één zonder verdieping en één zonder geometrie; elk staat in de juiste lijst.
6. **3D-blok**: de som van wand, vloer en kolom is 29,48 m³ bruto en 29,03 m³ netto.
   Dit is een meting, geen calculatieregel: beton wordt per element geboekt (zie fase 3).
6b. **Sparingen opgegeven**: bij de betonwand staat 1 sparing (1,00 × 1,50 m; 0,45 m³; 1,50 m²
   per zijde). Netto uit "bruto − sparingen" is gelijk aan netto uit de geometrie.
7. **API**:
   - Upload van het testmodel; daarna levert `GET` op de betonwand 9,00 / 8,55.
   - De hash van het origineel is na de upload ongewijzigd.
   - Een niet-IFC-bestand geeft een Nederlandse foutmelding.

### Frontend (Vitest voor losse rekenfuncties, Playwright voor de browser)

8. `oppervlakPolygoon`: een rechthoek van 2 × 3 m geeft 6,00 m², ook in een schuin vlak.
9. **Browsertest uit het stappenplan**: testmodel laden, betonwand aanklikken. Het paneel toont
   **9,00 m³ bruto** en **8,55 m³ netto**.
10. Modelboom: "00 Begane grond" bevat 4 elementen; zoeken op "kolom" laat 1 element over.
11. Wand, vloer en kolom selecteren: het 3D-blok toont 29,48 m³ bruto / 29,03 m³ netto.
12. Het importrapport toont de aantallen per klasse.
13. Tijdens het laden zijn er geen netwerkverzoeken buiten localhost.
14. **Laadtijd van het echte projectmodel**: wordt gemeten en gemeld (richtwaarde onder 1 minuut).
    De test wordt overgeslagen als er geen projectmodel is opgegeven (zie beslissing 2).

## 4. Deelstappen (een commit per stap)

| Stap | Inhoud |
|---|---|
| 1a0 | Testmodel met kozijn + aangepaste tests en overzicht van fase 0 |
| 1a | Inlezen + importrapport (backend) + tests 1 en 5 |
| 1b | Rekenregels, opgegeven sparingen en base quantities + tests 2, 3, 4, 6 en 6b |
| 1c | API + test 7 |
| 1d | Frontend: viewer, modelboom, eigenschappenpaneel (alle property sets) + tests 9 en 10 |
| 1e | Meten: 2D-vlak (vlak aanklikken of polygoon), 3D-blok, lengtemaat + tests 8, 11 en 12 |
| 1f | Offline-controle, laadtijd, startcommando, demo-instructie + tests 13 en 14 |
| 1g | *(optioneel, zie beslissing 1)* Demo op GitHub Pages |

Afsluiting: wat er gebouwd is, de testresultaten, open vragen voor Bastiaan en een demo-instructie
voor controlemoment 1.

## 5. Beslissingen voor Jordi

1. **Demo op GitHub Pages?** GitHub Pages kan geen Python draaien, dus de echte tool (eigen IFC
   uploaden en uitrekenen) kan daar niet staan. Wel mogelijk is een **demo met alleen het
   testmodel**: viewer, modelboom, paneel en meten, met vooraf door de backend uitgerekende waarden.
   Bastiaan kan daarmee online klikken; echte projecten gaan altijd via de lokale versie.
   *Advies: ja, als stap 1g.*
2. **Echte project-IFC's niet in de repo.** De repo is openbaar. Een projectmodel komt daarom in
   `projecten/` (staat niet in git) of op een eigen pad. Test 14 leest dat pad uit de omgevingsvariabele
   `IFC_PROJECTMODEL`. CLAUDE.md zegt nu nog "referentie/ … later project-IFC's"; dat pas ik aan.
3. **Akkoord met de versies uit §1** (alles vastgezet, updaten alleen in overleg).
4. **Template-correcties** (`docs/template_correcties.md`): uitvoeren als losse stap vóór 1a0. De
   correcties komen in de YAML en worden in fase 5 bij de export toegepast; het origineel blijft
   ongewijzigd.

## 6. Open vragen voor Bastiaan (fase 1)

a. ~~Zijvlak kolom~~: rondom, omtrek × hoogte (Bastiaan, 02-12-2026).

b. ~~Zijvlak vloer~~: de kant van de vloer (omtrek × dikte) plus de omtrek in m1 (Bastiaan, 02-12-2026).

c. ~~Bovenvlak wand met sparing~~ en d. ~~Netto in fase 1~~: opgelost door "voorlopig overal
   bruto, sparingen apart opgeven" (Bastiaan, 02-12-2026).

e. **Welk echt project** gebruiken we voor de laadtijd en de steekproef van 5 elementen? Het
   IFC-bestand graag lokaal aanleveren, niet via GitHub. *Laadtijd* = hoe lang het duurt van
   "bestand openen" tot het model in beeld staat en alle hoeveelheden berekend zijn
   (richtwaarde: onder 1 minuut).
