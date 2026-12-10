"""Fase 2a: de koppeltabel (config/stabu_koppeling.xlsx) lezen en controleren.

De opbouw van de koppeltabel (tabblad, kopregel, kolomnamen) staat in config/excel_mapping.yaml,
sectie `koppeltabel:`. Foute rijen doen niet mee en geven een melding met het rijnummer.
"""
from pathlib import Path

import openpyxl
import pytest
import yaml

from backend.app.excel.calculatieregels import lees_calculatieregels
from backend.app.koppelen import MEETWIJZEN, lees_koppeltabel

ROOT = Path(__file__).resolve().parents[1]
MAPPING = ROOT / "config" / "excel_mapping.yaml"
TEMPLATE = ROOT / "referentie" / "uittrekstaat_template.xlsx"
KOPPELTABEL = ROOT / "config" / "stabu_koppeling.xlsx"


@pytest.fixture(scope="module")
def regels():
    return lees_calculatieregels(MAPPING, TEMPLATE)


def _kolommen():
    return yaml.safe_load(MAPPING.read_text(encoding="utf-8"))["koppeltabel"]["kolommen"]


def _maak(pad: Path, rijen: list[dict], kolommen: dict | None = None, tabblad: str = "Koppeltabel"):
    kolommen = kolommen or _kolommen()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = tabblad
    velden = list(kolommen)
    ws.append([kolommen[v] for v in velden])
    for rij in rijen:
        ws.append([rij.get(v) for v in velden])
    wb.save(pad)
    return pad


def test_startversie_zonder_meldingen(regels):
    tabel, meldingen = lees_koppeltabel(MAPPING, KOPPELTABEL, regels)
    assert meldingen == []
    assert len(tabel) >= 8
    beton_wand = [r for r in tabel if "IfcWall" in r.ifc_klassen and r.materiaal_bevat == "beton"]
    assert {r.calculatieregel_id for r in beton_wand} == {"21.05"}
    assert len(beton_wand) >= 3


def test_hoeveelheid_op_naam_wordt_kolomletter(tmp_path, regels):
    pad = _maak(tmp_path / "k.xlsx", [
        {"ifc_klasse": "IfcWall", "materiaal_bevat": "beton", "calculatieregel": "21.05", "hoeveelheid": "beton",
         "meetwijze": "volume_netto"},
        {"ifc_klasse": "IfcWall", "materiaal_bevat": "beton", "calculatieregel": "21.05", "hoeveelheid": None,
         "meetwijze": "lengte"},
    ])
    tabel, meldingen = lees_koppeltabel(MAPPING, pad, regels)
    assert meldingen == []
    regel = next(r for r in regels if r.id == "21.05")
    beton = next(h for h in regel.hoeveelheden if h.naam == "beton")
    assert tabel[0].hoeveelheidskolom == beton.kolom
    assert tabel[1].hoeveelheidskolom is None  # hoofdhoeveelheid (m1)


def test_calculatieregel_als_getal_in_excel(tmp_path, regels):
    """Excel maakt van 21.10 al snel het getal 21.1; dat moet gewoon 21.10 blijven."""
    pad = _maak(tmp_path / "k.xlsx", [{"ifc_klasse": "IfcSlab", "calculatieregel": 21.1, "meetwijze": "bovenvlak"}])
    tabel, meldingen = lees_koppeltabel(MAPPING, pad, regels)
    assert meldingen == [] and tabel[0].calculatieregel_id == "21.10"


def test_foute_rijen_geven_melding_met_rijnummer(tmp_path, regels):
    pad = _maak(tmp_path / "k.xlsx", [
        {"ifc_klasse": "IfcWall", "calculatieregel": "99.99", "meetwijze": "volume_netto"},          # rij 2
        {"ifc_klasse": "IfcWall", "calculatieregel": "21.05", "hoeveelheid": "pizza",
         "meetwijze": "volume_netto"},                                                              # rij 3
        {"ifc_klasse": "IfcWall", "calculatieregel": "22.03", "meetwijze": "taartpunt"},             # rij 4
        {"ifc_klasse": "IfcWall", "calculatieregel": "22.03", "meetwijze": "volume_netto"},          # rij 5: m3 in m2
        {"ifc_klasse": "IfcMuur", "calculatieregel": "22.03", "meetwijze": "zijvlak_bruto_per_zijde"},  # rij 6
        {"calculatieregel": "22.03", "meetwijze": "zijvlak_bruto_per_zijde"},                        # rij 7: geen klasse
        {"ifc_klasse": "IfcWall", "materiaal_bevat": "kalkzandsteen", "calculatieregel": "22.03",
         "meetwijze": "zijvlak_bruto_per_zijde"},                                                   # rij 8: goed
    ])
    tabel, meldingen = lees_koppeltabel(MAPPING, pad, regels)
    assert [r.rij for r in tabel] == [8]
    tekst = "\n".join(meldingen)
    assert "Rij 2" in tekst and "99.99" in tekst
    assert "Rij 3" in tekst and "pizza" in tekst
    assert "Rij 4" in tekst and "taartpunt" in tekst
    assert "Rij 5" in tekst and "m3" in tekst and "m2" in tekst
    assert "Rij 6" in tekst and "IfcMuur" in tekst
    assert "Rij 7" in tekst
    assert len(meldingen) == 6


def test_lege_rijen_tellen_niet(tmp_path, regels):
    pad = _maak(tmp_path / "k.xlsx", [{}, {"ifc_klasse": "IfcSlab", "calculatieregel": "21.08", "meetwijze": "bovenvlak"}])
    tabel, meldingen = lees_koppeltabel(MAPPING, pad, regels)
    assert meldingen == [] and [r.rij for r in tabel] == [3]


def test_kolomnamen_komen_uit_de_mapping(tmp_path, regels):
    mapping = yaml.safe_load(MAPPING.read_text(encoding="utf-8"))
    mapping["koppeltabel"]["tabblad"] = "Regels"
    mapping["koppeltabel"]["kolommen"]["ifc_klasse"] = "Klasse"
    nieuwe_mapping = tmp_path / "mapping.yaml"
    nieuwe_mapping.write_text(yaml.safe_dump(mapping, allow_unicode=True), encoding="utf-8")
    pad = _maak(tmp_path / "k.xlsx", [{"ifc_klasse": "IfcSlab, IfcRoof", "calculatieregel": "21.08",
                                       "meetwijze": "bovenvlak"}],
                kolommen=mapping["koppeltabel"]["kolommen"], tabblad="Regels")
    tabel, meldingen = lees_koppeltabel(nieuwe_mapping, pad, regels)
    assert meldingen == [] and tabel[0].ifc_klassen == ["IfcSlab", "IfcRoof"]


def test_ontbrekende_kolom_is_een_duidelijke_fout(tmp_path, regels):
    kolommen = dict(_kolommen())
    del kolommen["meetwijze"]
    pad = _maak(tmp_path / "k.xlsx", [], kolommen=kolommen)
    with pytest.raises(ValueError, match="Meetwijze"):
        lees_koppeltabel(MAPPING, pad, regels)


def test_meetwijzen_tabblad_is_actueel():
    """Het tabblad Meetwijzen (ter info voor Bastiaan) noemt alle meetwijzen van de tool met hun eenheid."""
    wb = openpyxl.load_workbook(KOPPELTABEL, read_only=True)
    tabblad = yaml.safe_load(MAPPING.read_text(encoding="utf-8"))["koppeltabel"]["meetwijzen_tabblad"]
    rijen = {r[0]: r[1] for r in wb[tabblad].iter_rows(min_row=2, values_only=True) if r[0]}
    assert rijen == {naam: m.eenheid for naam, m in MEETWIJZEN.items()}


def test_meetwijzen_eenheden_zijn_geldig():
    assert {m.eenheid for m in MEETWIJZEN.values()} <= {"m1", "m2", "m3", "st", "kg"}
    assert MEETWIJZEN["zijvlak_bruto_2_zijden"].eenheid == "m2"
    assert MEETWIJZEN["wapening_via_kengetal"].eenheid == "kg"
    assert MEETWIJZEN["lengte"].eenheid == "m1"
