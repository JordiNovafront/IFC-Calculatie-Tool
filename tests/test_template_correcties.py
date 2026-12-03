"""Correcties op de uittrekstaat-template (docs/template_correcties.md, akkoord Jordi 03-12-2026).

Het origineel in referentie/ blijft onaangeroerd. De correcties staan in config/excel_mapping.yaml:
- de lezer past ze in het geheugen toe (zo kloppen eenheden en de nieuwe regel 22.30);
- de export (fase 5) past ze toe op de nieuwe kopie; dat doet `pas_correcties_toe`.
"""
import shutil

import openpyxl
import pytest

from backend.app.excel.calculatieregels import MappingFout, laad_mapping, lees_calculatieregels
from backend.app.excel.correcties import correctie_cellen, pas_correcties_toe


@pytest.fixture(scope="module")
def mapping_pad(root):
    return root / "config" / "excel_mapping.yaml"


@pytest.fixture(scope="module")
def template_pad(root, verwacht):
    return root / verwacht["excel"]["template"]


@pytest.fixture(scope="module")
def regels(mapping_pad, template_pad):
    return {r.id: r for r in lees_calculatieregels(mapping_pad, template_pad)}


@pytest.fixture(scope="module")
def gecorrigeerd(tmp_path_factory, mapping_pad, template_pad):
    """Een gecorrigeerde kopie zoals de export die later maakt."""
    wb = openpyxl.load_workbook(template_pad)
    pas_correcties_toe(wb, laad_mapping(mapping_pad))
    pad = tmp_path_factory.mktemp("correcties") / "gecorrigeerd.xlsx"
    wb.save(pad)
    return openpyxl.load_workbook(pad)


# --- de lezer -------------------------------------------------------------------------------

def test_steiger_en_schraagsteiger_gesplitst(regels):
    assert regels["22.29"].titel == "Steigerwerk"
    assert regels["22.29"].eenheid == "m2"
    assert regels["22.29"].hoeveelheden[0].totaalcel == "G304"
    assert regels["22.29"].invoerrijen == [293, 294, 295, 296]
    s = regels["22.30"]
    assert s.titel == "Schraagsteiger"
    assert (s.eenheid, s.hoeveelheden[0].totaalcel, s.invoerrijen) == ("m1", "G302", [298, 299, 300, 301])


def test_kelderwanden_eenheid_m2(regels):
    assert regels["21.18"].eenheid == "m2"


def test_na_isolatie_per_m2(regels):
    assert regels["37.01"].eenheid == "m2"


@pytest.mark.parametrize("rid", ["30.02", "30.04", "30.07"])
def test_aantal_kozijnen_in_stuks(regels, rid):
    aantal = regels[rid].hoeveelheidskolom("F")
    assert aantal.eenheid == "st"


def test_wapening_betonvloer_hoort_bij_betonvloer(regels):
    assert regels["21.08"].hoort_bij == "21.07"
    assert regels["21.07"].hoort_bij is None


def test_gecorrigeerde_waarschuwingen_zijn_gemarkeerd(regels):
    """Opgeloste template-fouten blijven zichtbaar, maar als 'Gecorrigeerd'."""
    for rid in ("21.05", "21.18", "22.29", "37.01"):
        assert all(w.startswith("Gecorrigeerd") for w in regels[rid].waarschuwingen), rid


# --- bewaking van het origineel ---------------------------------------------------------------

def test_correctie_controleert_de_oude_waarde(tmp_path, mapping_pad, template_pad):
    """Verandert Bastiaan de cel in het template, dan past de correctie niet meer: duidelijke fout."""
    kopie = tmp_path / "template.xlsx"
    shutil.copy(template_pad, kopie)
    kopie.chmod(0o644)
    wb = openpyxl.load_workbook(kopie)
    wb["§21"]["G217"] = "=SUM(G212:G216)"  # Bastiaan heeft het zelf al hersteld
    wb.save(kopie)
    with pytest.raises(MappingFout, match="G217"):
        lees_calculatieregels(mapping_pad, kopie)


def test_bereik_wordt_per_rij_uitgeschreven(mapping_pad):
    cellen = correctie_cellen(laad_mapping(mapping_pad))
    j = {c["cel"]: c for c in cellen if c["tabblad"] == "§21" and c["cel"].startswith("J")}
    assert sorted(j, key=lambda c: int(c[1:])) == [f"J{r}" for r in range(61, 75)]
    assert j["J61"]["was"] == "=G61*E61*D61" and j["J61"]["wordt"] == "=I61*G61*D61"


def test_origineel_blijft_onaangeroerd(template_pad, mapping_pad):
    voor = template_pad.read_bytes()
    wb = openpyxl.load_workbook(template_pad)
    pas_correcties_toe(wb, laad_mapping(mapping_pad))
    lees_calculatieregels(mapping_pad, template_pad)
    assert template_pad.read_bytes() == voor


# --- de gecorrigeerde kopie (voor de export in fase 5) ---------------------------------------

def test_kopie_bekisting(gecorrigeerd):
    ws = gecorrigeerd["§21"]
    assert ws["J60"].value == "=I60*G60*D60"  # was al goed, blijft staan
    assert ws["J61"].value == "=I61*G61*D61"
    assert ws["J74"].value == "=I74*G74*D74"
    assert ws["Q60"].value == "=M60*P60"  # wapening = beton x kengetal
    assert ws["Q74"].value == "=M74*P74"


def test_kopie_kelderwanden(gecorrigeerd):
    ws = gecorrigeerd["§21"]
    assert (ws["G217"].value, ws["H217"].value) == ("=SUM(G212:G216)", "m2")


def test_kopie_steigerwerk(gecorrigeerd):
    ws = gecorrigeerd["§22"]
    assert (ws["A302"].value, ws["G302"].value, ws["H302"].value) == (
        "Totaal schraagsteiger", "=SUM(G298:G301)", "m1")
    assert (ws["G304"].value, ws["H304"].value) == ("=SUM(G293:G297)", "m2")


def test_kopie_na_isolatie(gecorrigeerd):
    ws = gecorrigeerd["§37"]
    assert [ws[f"G{r}"].value for r in range(3, 7)] == [f"=F{r}*D{r}*C{r}" for r in range(3, 7)]
    assert [ws[f"H{r}"].value for r in (3, 4, 5, 6, 8)] == ["m2"] * 5
