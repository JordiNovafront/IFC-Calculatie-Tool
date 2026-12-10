# Plan fase 2 – Elementen koppelen aan STABU

Status: **akkoord (Jordi, 10-12-2026)**: alle oplossingen akkoord; NL-SfB mag als voorwaarde in de koppeltabel.

Doel (uit het stappenplan): na fase 2 heeft elk element één of meer koppelingen naar een calculatieregel
(en daarmee een STABU-hoofdstuk), automatisch voorgesteld en handmatig te corrigeren. De regels staan in
een koppeltabel die Bastiaan zelf beheert, niet in de code. Hoeveelheden uitrekenen per koppeling is fase 3;
in fase 2 leggen we alleen vast **wat** er met **welke maat** gekoppeld is.

## 1. Koppeltabel `config/stabu_koppeling.xlsx` (beheer Bastiaan)

Eén rij = één koppeling. Een element krijgt de koppelingen van **alle** rijen die erop passen (veel-op-veel:
een betonwand kan beton m³, bekisting m² en wapening kg krijgen).

| Kolom | Betekenis | Voorbeeld |
|---|---|---|
| IFC-klasse | één of meer klassen, komma's; subklassen tellen mee | `IfcWall` |
| Materiaal bevat | stuk tekst in de materiaalnaam (hoofdletters maken niet uit); leeg = elk | `beton` |
| Typenaam bevat | idem voor de typenaam; leeg = elk | |
| NL-SfB begint met | code uit het model (BIM basis ILS); leeg = elk | `21` |
| Calculatieregel | id uit de uittrekstaat | `21.05` |
| Hoeveelheid | naam van de hoeveelheidskolom van die regel; leeg = hoofdhoeveelheid | `beton` |
| Meetwijze | maat van de tool (lijst op tabblad "Meetwijzen") | `volume_netto` |
| Opmerking | vrij | |

- Alle ingevulde voorwaarden moeten kloppen; lege voorwaarden tellen niet.
- Tabblad **Meetwijzen** (door de tool gevuld, alleen ter info): alle maten met hun eenheid, bijv.
  `zijvlak_bruto_per_zijde` (m²), `volume_netto` (m³), `omtrek` (m1), `aantal` (st), plus
  `wapening_via_kengetal` (kg = volume × kengetal kg/m³; het kengetal volgt in fase 4).
- Sheetnaam, kopregel en kolomnamen staan in `config/excel_mapping.yaml` (sectie `koppeltabel:`), niet in code.
- **Controle bij inlezen** (melding per rij, met rijnummer): calculatieregel bestaat niet; hoeveelheid bestaat
  niet bij die regel; onbekende meetwijze; **eenheid van de meetwijze past niet bij de eenheid van de kolom**
  (bijv. m³ in een m²-kolom); onbekende IFC-klasse. Foute rijen doen niet mee, de rest wel.
- Ik maak een **startversie** met alleen rijen voor het testmodel (zie 6). Bastiaan vult de echte regels aan.

## 2. Automatisch voorstel

- Nieuw: `backend/app/koppelen.py` met `stel_koppelingen_voor(elementen, koppeltabel)`.
- Element krijgt het veld `nlsfb` (code uit de IfcClassificationReference waarvan het systeem "SfB" in de naam
  heeft). Ook overgenomen van het type als het element zelf geen code heeft.
- Onderdelen (lagen) worden niet los gekoppeld: het element als geheel telt (Bastiaan, 09-12-2026).
- Element zonder materiaal: rijen met een voorwaarde op materiaal passen niet. Past geen enkele rij, dan is het
  **niet gekoppeld** (komt in de lijst, valt nergens stilletjes onder).
- Status per element: **automatisch**, **handmatig** of **niet gekoppeld**.

## 3. Handmatig koppelen

- Nieuw tabblad **Koppelingen** in het rechterpaneel, voor de selectie (1 of meer elementen):
  - lijst van de koppelingen (regel, titel, hoeveelheid, meetwijze, bron);
  - **toevoegen**: zoeken op id of titel van de calculatieregel, hoeveelheid kiezen, meetwijze (voorgesteld
    op eenheid); **verwijderen**;
  - knop **"Alle elementen van dit type"** (zelfde typenaam) om de selectie uit te breiden;
  - knop **"Terug naar automatisch"**.
- **Handmatig wint altijd**: zodra je bij een element iets wijzigt, worden de koppelingen van dat element
  handmatig (de automatische worden overgenomen en zijn vanaf dan van jou). Een nieuwe koppeltabel of
  modelversie verandert handmatige elementen niet.
- Modelboom: filter **"Niet gekoppeld"** en een kleurstip per element (grijs = automatisch, blauw =
  handmatig, rood = niet gekoppeld). Het 3D-inkleuren per hoofdstuk is fase 3.

## 4. Projecten en opslag (SQLite)

- Nieuw begrip **project**: bij het openen kies je een project of maak je een nieuw project aan; een IFC in
  hetzelfde project is een **nieuwe modelversie**.
- Eén SQLite-bestand per project: `projecten/<project>/project.sqlite` (niet in git). Tabellen:
  `modelversies` (bestand, datum, SHA-256), `koppelingen` (velden van `Koppeling`), `handmatig`
  (GlobalIds met handmatige koppelingen).
- **Nieuwe modelversie**: elementen worden teruggevonden op GlobalId. Handmatige koppelingen blijven staan;
  automatische worden opnieuw voorgesteld. Elementen die verdwenen zijn, komen in het importrapport
  ("niet meer in het model, had koppelingen"), net als nieuwe elementen.
- Bestaande losse uploads van fase 1 blijven te openen (als project met één versie).

## 5. Online demo

De demo heeft geen server. Voorstel: de demo toont de **automatische koppelingen van het testmodel alleen
ter inzage** (vooraf berekend, net als de maten); handmatig koppelen en bewaren alleen in de lokale tool.

## 6. Tests (eerst geschreven) en verwachte uitkomsten

Startversie koppeltabel voor het testmodel (ter illustratie, Bastiaan bepaalt de echte regels):

| Element | Calculatieregel | Hoeveelheid | Meetwijze | Verwacht (fase 3) |
|---|---|---|---|---|
| Betonwand | 21.05 Traditionele bekisting | tot. M2 | zijvlak 2 zijden bruto | 60,00 m² |
| | 21.05 | beton | volume_netto | 8,55 m³ |
| | 21.05 | tot. Wap. | wapening_via_kengetal | (kengetal fase 4) |
| Betonvloer | 21.08 wapening/beton | tot. | bovenvlak | 80,00 m² |
| | 21.08 | beton | volume_netto | 20,00 m³ |
| Betonkolom | 21.05 | beton | volume_netto | 0,48 m³ |
| Kalkzandsteenwand | 22.03 Kalkzandsteen lijmblokken | tot. | zijvlak_bruto_per_zijde | 13,50 m² |
| Houten kozijn | 30.04 Houten buitenkozijnen | tot. / aantal | oppervlak / aantal | 1,50 m² / 1 st |

pytest:
- koppeltabel lezen: kolommen via mapping; foute rijen geven een melding met rijnummer (regel bestaat niet,
  kolom bestaat niet, meetwijze onbekend, eenheid past niet);
- testmodel: **5 van 5** elementen automatisch gekoppeld (het stappenplan noemt 4; sinds fase 1 zit het kozijn
  erin); de betonwand heeft minimaal 3 koppelingen;
- element zonder materiaal → "niet gekoppeld";
- NL-SfB als voorwaarde (klein eigen model met classificatie);
- lagen: alleen het element wordt gekoppeld, niet de lagen;
- handmatige koppeling overschrijft de automatische en blijft bewaard na herstart (nieuwe Opslag op dezelfde map);
- nieuwe modelversie (testmodel opnieuw, één element weg, één nieuw): handmatige koppelingen blijven,
  het verdwenen element staat in het rapport;
- API-tests voor koppelingen ophalen, toevoegen, verwijderen, terug naar automatisch.

Vitest: filter "niet gekoppeld", zoeken in calculatieregels, meetwijze-voorstel op eenheid.
Playwright: testmodel openen → alle elementen gekoppeld; element handmatig koppelen → herladen → nog steeds
handmatig; filter "niet gekoppeld"; demo: koppelingen ter inzage.

## 7. Stappen (commit na elke stap)

2a koppeltabel + inlezen + controles · 2b NL-SfB en automatisch voorstel · 2c projecten en SQLite ·
2d API · 2e frontend (paneel Koppelingen, filter, stippen) · 2f modelversies · 2g demo en documentatie
(`docs/fase2_demo.md`), alles groen → "wacht op akkoord".

## 8. Vragen

**Voor Jordi (nodig voor de start):**
1. Akkoord met projecten + modelversies zoals in 4?
2. Handmatig per element (zoals in 3), akkoord?
3. Demo: koppelingen alleen ter inzage (5), akkoord?

**Voor Bastiaan (mag tijdens de bouw):**
4. Opbouw van de koppeltabel (1): zo werkbaar? Alle passende rijen tellen mee: goed, of moet een specifiekere
   rij een algemene rij kunnen vervangen?
5. Welke calculatieregels horen bij betonwand, betonvloer en betonkolom? (Het template heeft geen aparte
   regel "betonwand"; mijn voorstel staat in de tabel van 6: 21.05 en 21.08.)
6. Mag NL-SfB in de koppeltabel als voorwaarde worden gebruikt, of liever alleen klasse + materiaal/type?
