# Demo fase 2 – elementen koppelen aan de calculatieregels (STABU)

Voor controlemoment 2 (Jordi en Bastiaan). Installeren en starten gaan zoals in `docs/fase1_demo.md`
(`start.bat` / `./start.sh`). Alles blijft op de eigen computer.

## Wat is er nieuw

- **Projecten.** Bovenin kies je een project, of maak je er een met **Nieuw project…**. Een IFC openen in
  een bestaand project maakt een **nieuwe modelversie**. **Laatste versie openen** opent de laatst
  geüploade versie zonder opnieuw te uploaden. Kies je "Nieuw project (naam van het bestand)", dan maakt
  de tool zelf een project met de naam van het IFC-bestand.
  Per project staat alles in `projecten/<project>/` met één SQLite-bestand `project.sqlite` (niet in git).
  Losse uploads uit fase 1 zijn vanzelf een project met één versie geworden.
- **Koppeltabel** `config/stabu_koppeling.xlsx` (beheer Bastiaan). Elke rij: IFC-klasse, eventueel
  "materiaal bevat", "typenaam bevat" en "NL-SfB begint met", en dan calculatieregel, hoeveelheid en
  meetwijze. Alle rijen die passen tellen mee (een betonwand kan dus naar m², beton en wapening).
  Het tabblad **Meetwijzen** geeft de lijst met meetwijzen en hun eenheid. Fouten in de tabel (regel bestaat
  niet, eenheid past niet, …) staan onderaan het paneel Koppelingen als melding, met het rijnummer.
  De tool leest de tabel opnieuw zodra het bestand is opgeslagen; herstarten is niet nodig.
- **Paneel Koppelingen** (rechts, tweede tabblad), voor de selectie (één of meer elementen):
  - lijst met regel, hoeveelheid, meetwijze en bron (automatisch/handmatig), met × om te verwijderen;
  - **Koppeling toevoegen**: zoek op nummer of omschrijving, kies de hoeveelheid; de meetwijze wordt
    voorgesteld op eenheid (alleen meetwijzen met de juiste eenheid staan in de lijst);
  - **Alle elementen van dit type**: selectie uitbreiden met elementen met dezelfde typenaam;
  - **Terug naar automatisch**: de handmatige keuzes weggooien; de koppeltabel bepaalt weer.
- **Handmatig wint altijd.** Zodra je bij een element iets wijzigt, worden alle koppelingen van dat element
  handmatig (de automatische worden overgenomen). Een nieuwe koppeltabel of modelversie verandert die
  elementen niet.
- **Modelboom**: een stip per element (grijs = automatisch, blauw = handmatig, rood = niet gekoppeld), een
  telling, en het filter **Alleen niet gekoppeld**. "Niet gekoppeld" = telt (nog) niet mee in de
  uittrekstaat, ook als je bij een element bewust alles hebt weggehaald.
- **Importrapport**: bij een nieuwe modelversie staat onderaan wat er verdwenen is (met de melding
  "had handmatige koppelingen") en wat er nieuw is. Elementen worden teruggevonden op GlobalId.
- **Online demo**: de koppelingen van het testmodel zijn te zien, maar alleen ter inzage.

## Demo met het testmodel (± 5 minuten)

1. Klik **Nieuw project…**, noem het "Demo fase 2", en open `tests/testmodel/testmodel_ifc4.ifc`.
   Links onder het filter staat "5 automatisch · 0 handmatig · 0 niet gekoppeld"; alle stippen zijn grijs.
2. Klik de **betonwand** en open het tabblad **Koppelingen**: 21.05 met tot. M2 (zijvlak bruto, 2 zijden),
   beton (volume netto) en tot. Wap. (wapening via kengetal). De **betonvloer** gaat naar 21.08, de kolom
   naar 21.05 (beton), de kalkzandsteenwand naar 22.03, het kozijn naar 30.04 (m² en aantal).
3. Klik de **betonkolom**. Typ `21.05` bij "Koppeling toevoegen", klik de regel, kies hoeveelheid
   "tot. M2": de meetwijzen in de lijst zijn alleen m²-meetwijzen. Kies "Zijvlak rondom" en **Koppelen**.
   De kolom wordt blauw (handmatig); de beton-koppeling staat er nog, nu ook als handmatig.
4. Ververs de pagina (F5), kies project "Demo fase 2" en **Laatste versie openen**: de kolom is nog steeds
   handmatig gekoppeld.
5. Open hetzelfde IFC nog een keer in dit project (nieuwe modelversie). Het project heeft nu 2 versies; in
   het importrapport staat "Geen elementen verdwenen". De kolom blijft handmatig.
6. Klik het **houten kozijn** en verwijder beide koppelingen met ×. Het kozijn wordt rood; vink
   **Alleen niet gekoppeld** aan: alleen het kozijn blijft over. **Terug naar automatisch** zet het terug.

## Voor Bastiaan: de koppeltabel invullen

- De startversie heeft alleen rijen voor het testmodel. Vul de rijen voor jullie eigen projecten aan.
- Meerdere klassen in één cel mag, gescheiden door een komma ("IfcWindow, IfcDoor"). Een subklasse telt mee
  (IfcWall past ook op IfcWallStandardCase).
- "Materiaal bevat" en "Typenaam bevat" kijken naar een deel van de tekst, hoofdletters maken niet uit.
- Hoeveelheid leeg = de hoofdhoeveelheid (eerste kolom) van de regel; anders de naam van de kolom, bijv. "beton".
- Na een wijziging van het tabblad Meetwijzen (nieuwe rekenregels): `.venv/bin/python tools/maak_koppeltabel.py --meetwijzen`
  werkt alleen dat tabblad bij; de eigen rijen blijven staan.
