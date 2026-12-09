# Demo fase 1 – IFC openen, bekijken en meten

Voor controlemoment 1 (Jordi en Bastiaan). Alles draait op de eigen computer; er gaat geen
projectdata naar internet.

## Online demo (alleen het testmodel)

https://jordinovafront.github.io/IFC-Calculatie-Tool/ → knop **Testmodel openen**. Werkt zonder
installatie, met vooraf door de backend berekende waarden (`frontend/demo-data/testmodel.json`).
Eigen IFC-bestanden worden in de online demo geweigerd; die gaan alleen via de lokale tool.
Bijwerken na een wijziging in de rekenregels: `.venv/bin/python tools/maak_demo_data.py` en committen
(een test waarschuwt als de demodata verouderd is). Publiceren gaat vanzelf via
`.github/workflows/demo-pages.yml` (GitHub → Settings → Pages → Source: **GitHub Actions**).

## Eenmalig installeren

Nodig: [uv](https://docs.astral.sh/uv/) (Python) en [Node.js](https://nodejs.org/) 20 of nieuwer.
Daarna haalt het startscript de rest zelf op (alleen de eerste keer is internet nodig).

## Starten

- Windows: dubbelklik `start.bat` in de map van de tool.
- macOS/Linux: `./start.sh`

De browser opent vanzelf op http://localhost:8000. Stoppen: Ctrl+C in het zwarte venster.
Geüploade modellen komen als kopie in `projecten/` (staat niet in git). Het originele IFC-bestand
wordt nooit gewijzigd.

## Demo met het testmodel (± 5 minuten)

1. Klik **IFC openen** en kies `tests/testmodel/testmodel_ifc4.ifc` (of sleep het bestand in het venster).
   Rechtsboven verschijnt "Model geladen … 5 elementen".
2. **Modelboom** (links): "00 Begane grond (5)". Typ `kolom` in het zoekveld: alleen de betonkolom blijft over.
   Kies "IFC-klasse" om per klasse te groeperen.
3. Klik de **betonwand** aan (in 3D of in de boom). Rechts staat:
   - volume bruto **9,00 m³**, netto **8,55 m³** (netto = bruto − opgegeven sparing);
   - zijvlak per zijde 30,00 / 28,50 m², bovenvlak 3,00 m², totaal oppervlak 67,80 / 66,30 m²;
   - de opgegeven sparing "Raamsparing" 1,00 × 1,50 m, gevuld met "Houten kozijn", dagkanten 1,50 m²;
   - de controle met de base quantities uit het IFC (verschil 0,0 %) en alle property sets.
4. Klik de **betonvloer**: 20,00 m³, zijvlak (kant van de vloer) 9,00 m², omtrek 36,00 m1, bovenvlak 80,00 m².
5. **3D-blok**: klik de wand, en met **Ctrl+klik** de vloer en de kolom. Het blok toont
   3 elementen, **29,48 m³ bruto / 29,03 m³ netto**.
6. Tabblad **Importrapport**: aantallen per IFC-klasse, verdiepingen, en lijsten van elementen zonder
   geometrie, materiaal of verdieping (bij het testmodel leeg).
7. **Meten** (knoppen bovenaan, steeds met dubbelklikken):
   - *Vlak meten*: dubbelklik op de voorkant van de betonwand → bruto **30,00 m²**, sparingen **1,50 m²**
     apart, netto **28,50 m²** (Bastiaan: sparingen apart).
   - *Polygoon meten*: dubbelklik de vier hoeken van de wand (de meting springt naar de hoekpunten),
     Enter → 30,00 m². Esc breekt af.
   - *Lengte meten*: dubbelklik begin- en eindpunt.
   - De metingen staan rechts onder elkaar met totalen; "Metingen wissen" maakt de lijst leeg.
   - Klik in de modelboom zoomt in op het element (Ctrl+klik niet).
   - Terug naar aanklikken: knop *Selecteren*.
8. **Alleen selectie**: selecteer bijv. de vloer en (Ctrl+klik) de kolom en klik op *Alleen selectie*: de rest
   verdwijnt. Een andere selectie terwijl de knop aan staat, wordt meteen de zichtbare set. Nog een keer
   klikken = alles weer zichtbaar. Bij een element in lagen blijven alle lagen zichtbaar.

## Laadtijd van een echt project (alleen op de eigen pc)

Echte project-IFC's gaan nooit in git of naar de cloud. Meten van de laadtijd:

```bash
cd frontend
IFC_PROJECTMODEL="D:/pad/naar/project.ifc" npm run e2e -- -g laadtijd
```

(Windows PowerShell: `$env:IFC_PROJECTMODEL="D:\pad\naar\project.ifc"; npm run e2e -- -g laadtijd`)
De test meldt `LAADTIJD: … s voor … elementen` (richtwaarde: onder 60 s).

## Alle tests draaien

```bash
.venv/bin/python -m pytest            # backend
cd frontend && npm test               # rekenfuncties (Vitest)
cd frontend && npx playwright install chromium   # eenmalig
cd frontend && npm run e2e            # browsertests (bouwt eerst de webpagina)
cd frontend && npm run e2e:demo       # browsertests van de online demo
```
