"""Fase 2b: automatisch koppelen met de koppeltabel, en NL-SfB uit het model."""
import importlib
from pathlib import Path

import pytest

for _m in ("aggregate", "classification", "context", "geometry", "project", "root", "spatial", "type", "unit"):
    importlib.import_module(f"ifcopenshell.api.{_m}")
from ifcopenshell import api

from backend.app.datamodel import Element, Koppeling
from backend.app.excel.calculatieregels import lees_calculatieregels
from backend.app.ifc.inlezen import lees_ifc
from backend.app.koppelen import KoppelRegel, koppelstatus, lees_koppeltabel, stel_koppelingen_voor

ROOT = Path(__file__).resolve().parents[1]
MAPPING = ROOT / "config" / "excel_mapping.yaml"


@pytest.fixture(scope="module")
def tabel():
    regels = lees_calculatieregels(MAPPING, ROOT / "referentie" / "uittrekstaat_template.xlsx")
    tabel, meldingen = lees_koppeltabel(MAPPING, ROOT / "config" / "stabu_koppeling.xlsx", regels)
    assert meldingen == []
    return tabel


@pytest.fixture(scope="module")
def testmodel():
    return lees_ifc(ROOT / "tests" / "testmodel" / "testmodel_ifc4.ifc")


def _el(gid, klasse, materiaal=None, type_naam=None, nlsfb=None, onderdeel_van=None):
    return Element(global_id=gid, ifc_klasse=klasse, materiaal=materiaal, type_naam=type_naam, nlsfb=nlsfb,
                   onderdeel_van=onderdeel_van)


def test_testmodel_alle_vijf_elementen_automatisch_gekoppeld(tabel, testmodel):
    koppelingen = stel_koppelingen_voor(testmodel.elementen, tabel)
    status = koppelstatus(testmodel.elementen, koppelingen, handmatig=set())
    assert len(status) == 5
    assert set(status.values()) == {"automatisch"}
    wand = next(e for e in testmodel.elementen if e.naam == "Betonwand")
    van_wand = [k for k in koppelingen if k.global_id == wand.global_id]
    assert len(van_wand) >= 3
    assert {k.calculatieregel_id for k in van_wand} == {"21.05"}
    assert all(k.bron.value == "automatisch" for k in koppelingen)


def test_kozijn_krijgt_m2_en_aantal(tabel, testmodel):
    koppelingen = stel_koppelingen_voor(testmodel.elementen, tabel)
    kozijn = next(e for e in testmodel.elementen if e.ifc_klasse == "IfcWindow")
    assert sorted(k.meetwijze for k in koppelingen if k.global_id == kozijn.global_id) == ["aantal", "oppervlak"]


def test_element_zonder_materiaal_is_niet_gekoppeld(tabel):
    elementen = [_el("a", "IfcWall", materiaal=None)]
    koppelingen = stel_koppelingen_voor(elementen, tabel)
    assert koppelingen == []
    assert koppelstatus(elementen, koppelingen, handmatig=set()) == {"a": "niet gekoppeld"}


def test_voorwaarden(tabel):
    regels = [
        KoppelRegel(rij=2, ifc_klassen=["IfcWall"], materiaal_bevat="Beton", calculatieregel_id="21.05",
                    meetwijze="lengte"),
        KoppelRegel(rij=3, ifc_klassen=["IfcSlab", "IfcRoof"], typenaam_bevat="kanaalplaat",
                    calculatieregel_id="21.08", meetwijze="bovenvlak"),
        KoppelRegel(rij=4, ifc_klassen=["IfcBeam"], nlsfb_begint_met="28.2", calculatieregel_id="21.20",
                    meetwijze="lengte"),
    ]
    elementen = [
        _el("subklasse", "IfcWallStandardCase", materiaal="BETON C20/25"),   # subklasse + hoofdletters
        _el("ander_materiaal", "IfcWall", materiaal="Kalkzandsteen"),
        _el("type", "IfcRoof", type_naam="Kanaalplaat 200"),
        _el("nlsfb", "IfcBeam", nlsfb="28.21"),
        _el("nlsfb_anders", "IfcBeam", nlsfb="27.10"),
        _el("geen_nlsfb", "IfcBeam"),
    ]
    gekoppeld = {k.global_id: k.calculatieregel_id for k in stel_koppelingen_voor(elementen, regels)}
    assert gekoppeld == {"subklasse": "21.05", "type": "21.08", "nlsfb": "21.20"}


def test_lagen_worden_niet_los_gekoppeld(tabel):
    elementen = [_el("wand", "IfcWall", materiaal="Beton"),
                 _el("laag", "IfcBuildingElementPart", materiaal="Beton", onderdeel_van="wand")]
    koppelingen = stel_koppelingen_voor(elementen, tabel)
    assert {k.global_id for k in koppelingen} == {"wand"}
    assert koppelstatus(elementen, koppelingen, handmatig=set()) == {"wand": "automatisch"}


def test_status_handmatig_wint():
    elementen = [_el("a", "IfcWall", materiaal="Beton"), _el("b", "IfcWall"), _el("c", "IfcWall")]
    koppelingen = [Koppeling(global_id="a", calculatieregel_id="21.05", meetwijze="aantal", bron="handmatig")]
    assert koppelstatus(elementen, koppelingen, handmatig={"a", "c"}) == {
        "a": "handmatig", "b": "niet gekoppeld",
        "c": "niet gekoppeld",  # handmatig alles weggehaald: telt niet mee in de uittrekstaat
    }


def test_nlsfb_uit_het_model(tmp_path):
    """NL-SfB-code uit IfcClassificationReference (ook via het type), alleen van een SfB-classificatie."""
    f = api.project.create_file(version="IFC4")
    project = api.root.create_entity(f, ifc_class="IfcProject", name="SfB")
    api.unit.assign_unit(f)
    gebouw = api.root.create_entity(f, ifc_class="IfcBuilding")
    api.aggregate.assign_object(f, products=[gebouw], relating_object=project)
    bg = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="BG")
    api.aggregate.assign_object(f, products=[bg], relating_object=gebouw)
    sfb = api.classification.add_classification(f, classification="NL/SfB (4 cijfers)")
    ander = api.classification.add_classification(f, classification="ARCHICAD Classification")
    wand = api.root.create_entity(f, ifc_class="IfcWall", name="Wand met code")
    balk = api.root.create_entity(f, ifc_class="IfcBeam", name="Balk via type")
    kolom = api.root.create_entity(f, ifc_class="IfcColumn", name="Kolom zonder SfB")
    balktype = api.root.create_entity(f, ifc_class="IfcBeamType", name="Balktype")
    api.type.assign_type(f, related_objects=[balk], relating_type=balktype)
    for el in (wand, balk, kolom):
        api.spatial.assign_container(f, products=[el], relating_structure=bg)
    api.classification.add_reference(f, products=[wand], identification="21.12", name="Wanden", classification=sfb)
    api.classification.add_reference(f, products=[balktype], identification="28.21", name="Balken",
                                     classification=sfb)
    api.classification.add_reference(f, products=[kolom], identification="Kolom", name="Kolom", classification=ander)
    pad = tmp_path / "sfb.ifc"
    f.write(str(pad))
    model = lees_ifc(pad)
    per_naam = {e.naam: e.nlsfb for e in model.elementen}
    assert per_naam == {"Wand met code": "21.12", "Balk via type": "28.21", "Kolom zonder SfB": None}
