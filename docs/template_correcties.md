# Correcties op de uittrekstaat-template

Status: **akkoord (Jordi, 03-12-2026) en uitgevoerd** in `config/excel_mapping.yaml` (`correcties:`), met tests in `tests/test_template_correcties.py`.

Bastiaan (via Jordi, 02-12-2026): de afwijkingen uit `docs/excel_analyse.md` zijn waarschijnlijk per
ongeluk ontstaan en mogen naar eigen inzien worden hersteld.

**Uitgangspunt:** het origineel in `referentie/` blijft onaangeroerd.

- Correcties die alleen de uitleesregels raken (eenheden, titels) komen in `config/excel_mapping.yaml`.
- Correcties aan formules komen als lijst `correcties:` in dezelfde YAML. De export (fase 5) past ze
  toe op de nieuwe kopie. Zo is elke wijziging zichtbaar, en kan Bastiaan ze terugdraaien.
- Herstelt Bastiaan later zijn eigen mastertemplate, dan vervangen we het bestand in `referentie/`
  (met een nieuwe hash) en vervallen de bijbehorende correcties.

| Regel | Wat er mis is | Voorstel |
|---|---|---|
| 21.05 Traditionele bekisting | J61:J74 = `G*E*D` (m1 × breedte × hoogte). Dat is de betonformule, niet de bekisting. Alleen J60 is goed: `I*G*D` (zijden × m1 × hoogte). | J61:J74 → `=I{r}*G{r}*D{r}`, zoals J60. |
| 21.05 | Kolom P "Wap." (kengetal) wordt nergens gebruikt. Bij de uitvoering bleek de oorzaak: tot. Wap. (Q60:Q74) = `M*G` (beton × lengte) in plaats van `M*P` (beton × kengetal). | Q60:Q74 → `=M{r}*P{r}`, zoals bij de andere betonregels. |
| 21.08 wapening/beton | Geen eigen titel. Volgens Bastiaan is dit het vervolg van de betonvloer (21.07): eerst beton, daaronder de wapening. | Code 21.08 blijft. In de YAML komen `hoort_bij: '21.07'` en de weergavetitel "Aanbrengen i.h.w.g betonvloer – beton/wapening". |
| 21.18 Kelderwanden | Totaal G217 = `SUM(G203:G216)` telt ook rij 203–205 van de stalen strip (21.17) mee. | G217 → `=SUM(G212:G216)`. |
| 21.18 | Eenheid totaalregel H217 = m1, invoer = m2. | H217 → `m2`. |
| 22.29 Steigerwerk | Steiger (m2, rij 293–296) en schraagsteiger (m1, rij 298–301) worden bij elkaar opgeteld ("m2/m1"). | Splitsen zonder rijen in te voegen: G302 `=SUM(G298:G301)` m1 "Totaal schraagsteiger" (nieuwe regel **22.30**), en G304 → `=SUM(G293:G297)` m2. Het aantal regels wordt dan 234. |
| 30.02 / 30.04 / 30.07 kozijnen | Totaal "aantal" heeft geen eenheid (er is geen eenheidcel naast). | In de YAML `eenheid: st` vastgelegd; het template blijft gelijk. |
| 37.01 Na-isolatie | Eenheid ontbreekt. Formule = aantal × lengte, dus m1. Na-isolatie gaat per m² (Bastiaan, 02-12-2026). | G3:G6 → `=F{r}*D{r}*C{r}` (aantal × hoogte × lengte, zoals bij de andere m²-regels). In H3:H6 en H8 `m2` invullen. |

Elke correctie noemt de oude waarde (`was`). Staat er iets anders in het template (bijvoorbeeld
omdat Bastiaan het zelf al heeft hersteld), dan stopt het programma met een melding die de cel noemt.

Tests (`tests/test_template_correcties.py`):
- de lezer ziet 22.29 (m2) en 22.30 (m1), 21.18 en 37.01 in m2, kozijnaantallen in st en 21.08 → 21.07;
- een gecorrigeerde kopie (zoals de export in fase 5 die maakt) bevat de nieuwe formules;
- het origineel heeft na lezen en corrigeren nog dezelfde inhoud;
- een gewijzigde cel in het template geeft een duidelijke fout;
- het verwachte aantal regels in `tests/verwacht.json` is 234.
