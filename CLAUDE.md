# CLAUDE.md – IFC-hoeveelhedentool BMN De Klerk

Lokale webtool die hoeveelheden uittrekt uit IFC-modellen voor de calculatie van BMN De Klerk.
Opdrachtgever: Bastiaan (werkvoorbereider/calculator). Bouwer: Jordi Aantjes (ICT).
Volledig stappenplan: `docs/stappenplan.md` (origineel: `referentie/Stappenplan_…pdf`).

## Fasenplan en status

| Fase | Inhoud | Status | Tag |
|---|---|---|---|
| 0 | Projectopzet, datamodel, testmodel, excel_mapping.yaml | akkoord (Jordi, 02-12-2026; 89 tests groen) | `fase-0-akkoord` |
| 1 | IFC importeren, viewer, meten, importrapport | akkoord (Jordi, 10-12-2026; pytest 331, Vitest 23, Playwright 10+2 groen) | `fase-1-akkoord` |
| 2 | Elementen koppelen aan STABU (koppeltabel, handmatig, bewaren) | wacht op akkoord (pytest 363, Vitest 39, Playwright 14+3 groen) | – |
| 3 | Hoeveelheden berekenen, overzicht, ingekleurd 3D | open | – |
| 4 | Meetinstellingen en aan/uitvinken, profiel "BMN standaard" | open | – |
| 5 | Export: ingevulde uittrekstaat + ingekleurd IFC met BMN_Calculatie | open | – |

Status: `open` / `bezig` / `wacht op akkoord` / `akkoord`. Werk deze tabel bij bij elke statuswijziging.

## Werkafspraken (hard)

- **Bouw alleen de fase die aan de beurt is.** Na elke fase stoppen en wachten tot Jordi schrijft
  "Fase X akkoord". Nooit uit jezelf aan de volgende fase beginnen.
- Elke fase begint met een plan (incl. tests en verwachte uitkomsten); pas na akkoord code schrijven.
- Eerst tests, dan code. Een fase is pas klaar als alle tests groen zijn.
- Afsluiting per fase: wat gebouwd is, testresultaten, open vragen voor Bastiaan, korte demo-instructie.
- **Nooit de opbouw van onze Excel-bestanden hardcoden.** Sheetnamen, rijen en kolommen staan in
  `config/excel_mapping.yaml`. Koppelregels staan in `config/stabu_koppeling.xlsx` (beheer Bastiaan).
- Rekenregels zijn losse functies met een herkenbare Nederlandse naam (bijv. `zijvlak_netto_2_zijden`)
  en een docstring in gewone taal die een bouwkundige kan nalezen.
- `referentie/` is **alleen-lezen** (test controleert de SHA-256-hashes; schrijfbeveiliging optioneel).
  Nooit het originele IFC of template wijzigen; exports zijn altijd nieuwe bestanden.
- UI in het Nederlands. Vakbegrippen (uittrekstaat, calculatieregel, meetwijze, STABU, sparing,
  dagkant, zijvlak) blijven Nederlands, ook in code.
- **Twijfel over een bouwkundige keuze** (dagkanten, overlap bij aansluitingen, meetwijze, bruto/netto)?
  Vragen aan Bastiaan via Jordi; niet zelf beslissen. Leg open vragen vast onderaan dit bestand.
- Commit na elke afgeronde deelstap; tag na akkoord (`fase-N-akkoord`).
- Alles lokaal; geen projectdata naar externe diensten.
- Controleer actuele API's (IfcOpenShell 0.8.x, That Open Engine) in docs/bron vóór je code schrijft.
- **IfcOpenShell blijft op 0.8.5** (vastgezet in `pyproject.toml`). Updaten alleen na goedkeuring van Bastiaan.

## Techniek

- Backend: Python 3.12, FastAPI, IfcOpenShell 0.8.5, openpyxl 3.1.5, pydantic 2, PyYAML. Tests: pytest.
- Frontend (vanaf fase 1): TypeScript, Vite, That Open Engine (`@thatopen/components`,
  `@thatopen/components-front`). Browsertests: Playwright.
- Opslag: **SQLite, één bestand per project** (`projectdb.py`). Automatische koppelingen worden niet bewaard
  maar steeds opnieuw uit de koppeltabel berekend; alleen handmatige koppelingen staan in de database.

### IfcOpenShell 0.8.5 – aandachtspunten

- API-submodules expliciet importeren: `import ifcopenshell.api.root` enz. (`ifcopenshell.api.pset`
  bestaat pas na import).
- IFC2x3 vereist OwnerHistory: maak eerst `IfcApplication` + `IfcPersonAndOrganization` aan
  (`api.owner.add_application`, `add_person`, `add_organisation`, `add_person_and_organisation`).
- `api.geometry.add_*_representation` neemt maten in **meters** en rekent om naar de projecteenheid;
  zelf aangemaakte profielen (`IfcRectangleProfileDef`) staan in projecteenheid (testmodel: mm).
- Openingen: `api.feature.add_feature(feature=opening, element=wand)` (niet meer `void.add_opening`).
- Validatie: `ifcopenshell.validate.validate(f, ifcopenshell.validate.json_logger())`.
- **Geometrie:** houd het resultaat van `ifcopenshell.geom.create_shape(...)` in een variabele zolang je
  `.geometry.verts` gebruikt. Een gekoppelde aanroep `create_shape(...).geometry.verts` geeft geheugenrommel.

## Commando's

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r pyproject.toml --extra test
.venv/bin/python -m pytest                       # alle tests
chmod a-w referentie/*.xlsx referentie/*.pdf        # optioneel: referentie/ schrijfbeveiligen (git bewaart dit niet)
.venv/bin/python tools/maak_testmodel.py          # testmodel IFC4 + IFC2x3 opnieuw genereren
.venv/bin/python tools/genereer_excel_mapping.py  # excel_mapping.yaml opnieuw genereren uit het template
.venv/bin/python tools/maak_overzicht.py          # docs/fase0_overzicht.html opnieuw maken
./start.sh   (Windows: start.bat)                 # tool starten: bouwt zo nodig de webpagina, opent de browser
.venv/bin/python -m backend.app.main --open       # alleen de server (POORT, IFC_PROJECTEN_MAP instelbaar)
cd frontend && npm ci && npm run build            # webpagina bouwen (frontend/dist, door de server geleverd)
cd frontend && npm run dev                        # ontwikkelen met Vite (proxy /api → :8000)
cd frontend && npm test                           # Vitest (rekenfuncties)
cd frontend && npm run e2e                        # Playwright (bouwt eerst; eigen server op :8765, tijdelijke projectenmap)
IFC_PROJECTMODEL=<pad> npm run e2e -- -g laadtijd # laadtijd echt project, alleen op Jordi's pc
cd frontend && npm run e2e:demo                   # browsertests online demo (statisch, zonder backend)
.venv/bin/python tools/maak_demo_data.py          # demodata testmodel opnieuw (na wijziging rekenregels/koppeltabel)
.venv/bin/python tools/maak_koppeltabel.py --meetwijzen  # alleen tabblad Meetwijzen van de koppeltabel bijwerken
```

Online demo (GitHub Pages, alleen testmodel): `vite build --mode demo` → `frontend/dist-demo`, gepubliceerd door
`.github/workflows/demo-pages.yml`. In demo-modus leest `src/api.ts` `demo/testmodel.json` i.p.v. de server.

Frontend-aandachtspunten (That Open 3.6): `import "@thatopen/fragments/inline"` + `FragmentsManager.getWorker()`
geeft een lokale worker; `IfcLoader.setup({autoSetWasm:false, wasm:{path:<eigen>/wasm/, absolute:true}})`,
anders haalt That Open bestanden van unpkg. `npm` heeft `legacy-peer-deps=true` nodig (`.npmrc`).
"Vlak" van de raycast geeft alleen de buitenrand: vlak meten telt daarom zelf de driehoeken van het element (netto)
en zoekt bruto in `maten.vlakken` van de backend (`src/vlak.ts`, richting three→IFC = (x, −z, y)).

`tools/maak_overzicht.py` maakt `docs/fase0_overzicht.html`: losse, offline overzichtspagina voor het
controlemoment van Bastiaan (draait ook de tests). Dit is niet de tool zelf.

`tools/genereer_excel_mapping.py` is een eenmalig hulpmiddel. Daarna is `config/excel_mapping.yaml`
leidend en wordt hij met de hand bijgehouden; opnieuw genereren overschrijft handmatige wijzigingen
(het script weigert zonder `--overschrijf`).

## Mappenstructuur

```
backend/app/
  datamodel.py              Element, Calculatieregel, Koppeling, Meetinstellingen (pydantic)
  excel/calculatieregels.py leest calculatieregels uit de Excel via config/excel_mapping.yaml
  excel/correcties.py       correcties op het template (in het geheugen en op de exportkopie)
  ifc/inlezen.py            IFC openen, elementen + importrapport
  ifc/maten.py              rekenregels per element (maten, sparingen, base-quantity-controle, 3D-blok)
  koppelen.py               meetwijzen, koppeltabel inlezen + controles, automatisch voorstel, status
  koppelbasis.py            calculatieregels + koppeltabel, opnieuw gelezen als een bestand wijzigt
  projectdb.py              SQLite per project: modelversies, elementen per versie, handmatige koppelingen
  projecten.py              projecten en modelversies in de projectenmap, koppelingen, versievergelijking
  main.py                   FastAPI-server (API + webpagina uit frontend/dist)
config/
  excel_mapping.yaml        opbouw van de uittrekstaat (tabbladen, rijen, kolommen, cellen)
  ifc_hoeveelheden.yaml     soorten (IFC-klassen) en koppeling base quantities → onze maten
  stabu_koppeling.xlsx      koppeltabel (tabblad Koppeltabel + Meetwijzen), beheer Bastiaan
docs/
  stappenplan.md            het volledige stappenplan
  fase1_plan.md             plan fase 1 (akkoord 03-12-2026)
  fase1_demo.md             installeren, starten en demo controlemoment 1
  fase2_plan.md             plan fase 2 (akkoord 10-12-2026)
  fase2_demo.md             demo controlemoment 2 + uitleg koppeltabel voor Bastiaan
  template_correcties.md    correcties op het template (uitgevoerd)
  testmodel_handberekening.md  handberekening van het testmodel voor Bastiaan
  excel_analyse.md          gegenereerd: uitgelezen calculatieregels + controles op het template
  fase0_overzicht.html      gegenereerd: offline overzichtspagina controlemoment 0 (dubbelklikken)
frontend/                   Vite + TypeScript + That Open Engine
  src/viewer.ts             3D-viewer, selectie, meten;  src/main.ts  pagina en panelen-logica
  src/paneel.ts             html van eigenschappen, 3D-blok, importrapport
  src/koppelingen.ts        zoeken in regels, meetwijze-voorstel, filter niet gekoppeld (Vitest)
  src/opmaak.ts, modelboom.ts  losse functies (Vitest);  e2e/  Playwright-tests;  e2e-demo/  demo-tests
  demo-data/testmodel.json  vooraf berekende waarden testmodel (gegenereerd, in git)
start.sh / start.bat        tool starten
referentie/                 ALLEEN-LEZEN: template, stappenplan-PDF (géén project-IFC's: repo is openbaar)
projecten/                  NIET IN GIT: <project>/project.json, project.sqlite, <model_id>/<bestand>.ifc + model.json
tests/
  verwacht.json             verwachte waarden testmodel + verwacht aantal calculatieregels
  testmodel/                gegenereerde testmodellen (IFC4, IFC2x3, IFC4 30° gedraaid)
tools/
  maak_testmodel.py         genereert het testmodel met IfcOpenShell
  genereer_excel_mapping.py eenmalige scan van het template → excel_mapping.yaml
  maak_overzicht.py         maakt docs/fase0_overzicht.html
  maak_demo_data.py         vooraf berekende testmodelwaarden voor de online demo
  maak_koppeltabel.py       startversie config/stabu_koppeling.xlsx (weigert zonder --overschrijf)
```

## Datamodel (backend/app/datamodel.py)

- **Element**: `global_id`, `ifc_klasse`, `naam`, `type_naam`, `materiaal`, `verdieping`, `onderdeel_van`
  (GlobalId van het element waar een laag/onderdeel bij hoort; onderdelen tellen niet los).
  Leeg materiaal/verdieping = `None` (komt in het importrapport, fase 1).
- **Calculatieregel**: één blok in de uittrekstaat (titel + kopregel + invoerrijen + totaal).
  `id` = `<hoofdstuk>.<volgnummer>` (bijv. `21.05`), want titels zijn niet uniek.
  Velden: `hoofdstuk`, `tabblad`, `titel`, `omschrijving`, `hoeveelheden` (lijst van
  `Hoeveelheidskolom`: naam, kolom, eenheid, totaalcel, verliescel/-percentage),
  `invoerkolommen` (kolom → kopnaam, bijv. `C: lengte`, `M: Wap.`), `invoerrijen`, `waarschuwingen`.
  De eerste hoeveelheidskolom is de hoofdhoeveelheid; overige zijn afgeleid (bijv. beton m3, wapening kg).
- **Koppeling** (veel-op-veel element ↔ calculatieregel): `global_id`, `calculatieregel_id`,
  `hoeveelheidskolom` (welke uitkomst van de regel; `None` = hoofdhoeveelheid), `meetwijze`
  (naam van de rekenregel-functie), `meegenomen` (aan/uit), `reden_uitgesloten`, `bron`
  (automatisch/handmatig). Unieke sleutel: (global_id, calculatieregel_id, hoeveelheidskolom).
- **Meetinstellingen**: `bruto_netto`, `sparing_drempel_m2`, `zijden`, `dagkanten_meenemen`,
  `kengetallen`, `afronding_decimalen`, `opslag_procent` (standaard 0). Bouwkundige standaarden
  zijn nog **niet vastgesteld** (`None`) – Bastiaan bepaalt ze in fase 4 (profiel "BMN standaard").
  Instellingen per calculatieregel overschrijven de globale.
- **Project**: bundelt elementen, calculatieregels, koppelingen en instellingen; hulpfuncties
  `koppelingen_van_element`, `elementen_van_regel`.

## Testmodel (tools/maak_testmodel.py → tests/testmodel/)

Eén verdieping "00 Begane grond", lengte-eenheid mm, vaste GlobalIds (in `tests/verwacht.json`).
Betonvloer 10×8×0,25 m (bovenkant = peil 0), betonwand 10×3×0,30 m óp de vloer langs de rand,
raamsparing 1,00×1,50 m in de wand (borstwering 0,90 m), betonkolom 0,40×0,40×3,00 m vrij op de vloer,
kalkzandsteenwand 5,00×2,70×0,10 m vrij op de vloer, houten kozijn (IfcWindow, 67×114 mm, buitenmaat
1,00×1,50 m) in de raamsparing. Geen overlap tussen elementen.
Elk bouwelement: materiaal (IfcMaterial), type, verdieping en base quantities.

## Beslissingen

- Calculatie-Excel = uittrekstaat-template (`referentie/uittrekstaat_template.xlsx`) zolang er geen
  aparte calculatie-Excel nodig is (Jordi, 26-11-2026).
- Opslag SQLite per project (Jordi, 26-11-2026).
- Tabbladen zonder hoeveelheidskolommen (§10 en §16 sloop-prijslijsten, §47, Installaties) leveren
  geen calculatieregels op – voorlopig, ter bevestiging door Bastiaan.
- Hoofdhoeveelheid van een regel = eerste uitkomstkolom met formule in de totaalregel; opgetelde
  invoerkolommen (bijv. 'aantal' bij kozijnen §30) komen als afgeleide hoeveelheid achteraan.
- Uitzondering op "alles lokaal": de overzichtspagina fase 0 (testmodel, opbouw template, open vragen;
  geen projectdata) staat als privé-Artifact op claude.ai, op verzoek van Jordi (02-12-2026). Maken met
  `tools/maak_overzicht.py --voor-publicatie --uitvoer <pad>`. Echte projectdata nooit online zetten.
- Template-check fase 0: geen macro's, afbeeldingen, grafieken of voorwaardelijke opmaak. openpyxl
  verliest bij opslaan wel de binaire printerinstellingen (`xl/printerSettings/*.bin`) – meenemen in fase 5.
- **Antwoorden Bastiaan op de vragen van fase 0** (via Jordi, 02-12-2026):
  - Eén blok = één calculatieregel; beton en wapening zijn afgeleide hoeveelheden van dat blok.
  - **Beton per element benoemen**: beton m³ komt bij de calculatieregel van het element (bijv. alle
    betonvloeren van het project in de vloerregel). Er komt geen losse post "betonmortel".
    De fase-3-waarden in `tests/verwacht.json` (betonmortel 29,03; netto bekisting) worden in het
    plan van fase 3 herzien.
  - De afwijkingen in het template zijn per ongeluk ontstaan en mogen naar eigen inzien worden
    hersteld. Het origineel blijft onaangeroerd; het voorstel staat in `docs/template_correcties.md`.
  - Het testmodel krijgt een eenvoudig kozijnprofiel in de raamsparing (fase 1, stap 1a0).
  - Meetwijze verschilt per onderdeel. **Voorlopig overal bruto; netto = bruto − opgegeven
    sparingshoeveelheden** (sparingen apart getoond). Definitief per onderdeel in fase 4.
  - 21.08 "wapening/beton" is het vervolg van de betonvloer (21.07): eerst beton, daaronder de wapening.
  - Het aantal calculatieregels (233) kan nog veranderen naarmate we verder testen.
- **Antwoorden Bastiaan op de vragen van fase 1** (via Jordi, 02-12-2026):
  - Zijvlak kolom = rondom (omtrek × hoogte; testkolom 4,80 m²).
  - Zijvlak vloer = de kant van de vloer (omtrek × dikte; testvloer 9,00 m²), plus de omtrek (36,00 m1).
  - Na-isolatie (37.01) gaat per m²; formule en eenheid worden gecorrigeerd (`docs/template_correcties.md`).

- **Plan fase 1 akkoord** (Jordi, 03-12-2026), met:
  1. Demo op GitHub Pages met alleen het testmodel (stap 1g). Echte projecten alleen lokaal.
  2. **Echte project-IFC's nooit in de repo** (de repo is openbaar). Ze staan in `projecten/` of op een
     eigen pad; de laadtijdtest leest het pad uit `IFC_PROJECTMODEL` en draait op Jordi's eigen pc.
     Project-IFC's ook niet aan Claude geven (cloudomgeving = externe dienst).
  3. Versies vastgezet zoals in `docs/fase1_plan.md`.
  4. Template-correcties uitgevoerd vóór fase 1 (`correcties:` in `config/excel_mapping.yaml`;
     234 calculatieregels).

- **Antwoorden fase 1, deel 2** (Jordi, 04-12-2026):
  - Jordi heeft een echt projectmodel aan deze sessie gegeven voor de laadtijd en de steekproef
    (uitzondering op beslissing 2 hieronder, door Jordi zelf). Het staat alleen in `projecten/` (niet in
    git); naam, getallen en uitkomsten komen niet in de repo of online. Laadtijd: ruim onder de 60 s.
    Lessen zijn nagebouwd met eigen kleine modellen in `tests/test_projectmodel_lessen.py`.
  - **Vlak meten: sparingen apart** (bruto = vlak zonder sparingen, sparingen apart, netto).
- **Correcties na de steekproef** (04-12-2026, geen bouwkundige keuzes):
  - balklengte langs de balk zelf (de plaatsing ligt niet altijd langs de balk);
  - gat al in de vorm (Brep) + IfcOpeningElement: niet dubbel aftrekken; bruto = vorm + sparingen;
  - elementen met alleen een as en hun vorm in onderdelen: apart in het importrapport (sinds 09-12: als 1 element gemeten);
  - vloer: `Width` = dikte (IFC-norm), `Depth` = breedte; dikte en bovenvlak loodrecht op de plaat
    (schuin dak: kopse kant telt niet als bovenvlak).

- **Antwoorden Bastiaan op de open vragen van de steekproef** (via Jordi, 09-12-2026):
  1. Wandlengte: de daadwerkelijke (getekende) lengte; overlap bij aansluitingen niet dubbel rekenen.
  2. Zijvlak balk = alleen de zijkanten (maat `zijvlak_zijkanten`; geen vergelijking met OuterSurfaceArea).
  3. Element in lagen = 1 element: maten van de lagen samen (raakvlakken tussen lagen en vlakken aan de
     spouw tellen niet als buitenvlak). De lagen staan niet in de modelboom en tellen niet in het rapport;
     een klik op een laag selecteert het element.
  4. Gat in de vorm van een vloer (zonder losse sparing) = sparing ("Gat in de vorm"); bruto = met het gat
     dicht. De rand van het gat telt niet in de omtrek en niet in het zijvlak rondom. Een gat telt alleen als
     je er van boven dwars doorheen kijkt (bij lagen: door alle lagen).
  5. Voorzetwand waarvan alleen de afwerkplaat is getekend: wanddikte uit het IFC (Width; regelwerk + plaat).
     Regel in de tool: getekende dikte meer dan 10 % dunner dan Width → dikte = Width, volume = zijvlak × Width.
- **Antwoorden Bastiaan** (via Jordi, 09-12-2026, tweede ronde):
  - Kozijnen: de buitenste maten aanhouden → grootste van OverallWidth/OverallHeight en de base quantity
    Width/Height (`buitenmaat_kozijn`); geen van beide in het IFC → de getekende vorm.
  - Voorzetwand: rekenen in m² eenzijdig (maat "Zijvlak bruto, 1 zijde"). Dikte en volume blijven uit het IFC
    (regel hierboven, ter informatie); de koppeling aan de calculatieregel volgt in fase 2.
- Knop **Alleen selectie** (Jordi, 09-12-2026): alleen de geselecteerde elementen tonen (met hun lagen);
  opnieuw klikken = alles tonen. That Open `OBC.Hider` (`isolate`, `set(true)`).
- Omtrek in de plattegrond: punten op dezelfde plek in de plattegrond tellen als één punt (vloer met
  afschot in treden: de overgangen tussen hoogtes zijn geen rand). (09-12-2026, geen bouwkundige keuze)

- Kozijn met uitstekende delen (Bastiaan: "naar eigen inzicht", via Jordi 10-12-2026): de kozijnmaat blijft de
  buitenmaat van het kozijn; een waterslag/vensterbank in de vorm telt niet mee (eigen post in de calculatie).
  Is de getekende vorm meer dan 1 cm groter, dan krijgt het kozijn een melding (`vorm_groter_dan_kozijnmaat`).

- **Plan fase 2 akkoord** (Jordi, 10-12-2026; "alle genoemde oplossingen akkoord"):
  projecten met modelversies in SQLite; handmatig koppelen per element (handmatig wint); demo toont koppelingen
  alleen ter inzage; koppeltabel zoals in het plan (alle passende rijen tellen); startregels 21.05 voor betonwand
  en -kolom, 21.08 voor de betonvloer; **NL-SfB mag als voorwaarde** in de koppeltabel.

- Element waarvan handmatig alle koppelingen zijn weggehaald: status "niet gekoppeld" (rood, telt niet mee),
  maar het blijft handmatig (valt niet terug op de koppeltabel). (10-12-2026, geen bouwkundige keuze)

## Open vragen voor Bastiaan

1. (Fase 2) Regel 21.05 "Traditionele bekisting" heeft als hoofdhoeveelheid **tot. M1**. In de startversie van de
   koppeltabel vullen betonwand en -kolom alleen tot. M2, beton en wapening. Moet de wand/kolom ook de m1 vullen
   (bijv. wandlengte of kolomhoogte)?
2. (Fase 2) De koppeltabel heeft nu alleen rijen voor het testmodel. Bastiaan vult de rijen voor de eigen
   projecten aan (uitleg in `docs/fase2_demo.md`).
