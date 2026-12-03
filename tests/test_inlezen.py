"""Fase 1, stap 1a: IFC inlezen en importrapport.

Het importrapport laat zien wat er in het model zit (aantal per IFC-klasse, verdiepingen) en wat
ontbreekt (elementen zonder geometrie, materiaal of verdieping), zodat Bastiaan modelfouten
herkent als modelfout en niet als fout van de tool.
"""
import hashlib
import importlib

import numpy as np
import pytest

import ifcopenshell

for _m in ("aggregate", "context", "geometry", "material", "project", "root", "spatial", "unit"):
    importlib.import_module(f"ifcopenshell.api.{_m}")
from ifcopenshell import api  # noqa: E402

from backend.app.ifc.inlezen import IfcLeesFout, lees_ifc  # noqa: E402

SCHEMAS = ["IFC4", "IFC2X3"]


@pytest.fixture(scope="module", params=SCHEMAS)
def gelezen(request, root, verwacht):
    pad = root / verwacht["testmodel"]["bestanden"][request.param]
    return request.param, lees_ifc(pad)


def test_schema_en_aantal(gelezen, verwacht):
    schema, model = gelezen
    assert model.schema_naam == schema
    assert len(model.elementen) == verwacht["testmodel"]["aantal_bouwelementen"]


@pytest.mark.parametrize("sleutel", ["betonwand", "betonvloer", "betonkolom", "kalkzandsteenwand", "houten_kozijn"])
def test_element_gegevens(gelezen, verwacht, sleutel):
    _, model = gelezen
    v = verwacht["testmodel"]["elementen"][sleutel]
    el = model.element(v["global_id"])
    assert (el.ifc_klasse, el.naam, el.type_naam, el.materiaal, el.verdieping) == (
        v["ifc_klasse"], v["naam"], v["type_naam"], v["materiaal"], v["verdieping"])


def test_sparing_is_geen_los_element(gelezen, verwacht):
    _, model = gelezen
    sparing = verwacht["testmodel"]["sparingen"]["raamsparing"]["global_id"]
    assert sparing not in {e.global_id for e in model.elementen}


def test_importrapport_testmodel(gelezen):
    _, model = gelezen
    r = model.rapport
    assert r.per_klasse == {"IfcColumn": 1, "IfcSlab": 1, "IfcWall": 2, "IfcWindow": 1}
    assert r.aantal_elementen == 5
    assert [(v.naam, v.hoogte, v.aantal_elementen) for v in r.verdiepingen] == [("00 Begane grond", 0.0, 5)]
    assert r.zonder_geometrie == [] and r.zonder_materiaal == [] and r.zonder_verdieping == []
    assert r.lengte_eenheid == "mm"


def test_origineel_blijft_onaangeroerd(root, verwacht):
    pad = root / verwacht["testmodel"]["bestanden"]["IFC4"]
    voor = hashlib.sha256(pad.read_bytes()).hexdigest()
    lees_ifc(pad)
    assert hashlib.sha256(pad.read_bytes()).hexdigest() == voor


def test_geen_ifc_geeft_nederlandse_fout(tmp_path):
    pad = tmp_path / "geen_model.ifc"
    pad.write_text("Dit is geen IFC-bestand", encoding="utf-8")
    with pytest.raises(IfcLeesFout, match="geen geldig IFC-bestand"):
        lees_ifc(pad)


def test_bestand_bestaat_niet(tmp_path):
    with pytest.raises(IfcLeesFout, match="niet gevonden"):
        lees_ifc(tmp_path / "bestaat_niet.ifc")


# --- rommelmodel: een model met de fouten die we in de praktijk tegenkomen -------------------

def _rommelmodel(pad):
    f = api.project.create_file(version="IFC4")
    project = api.root.create_entity(f, ifc_class="IfcProject", name="Rommel")
    api.unit.assign_unit(f)
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body",
                                   target_view="MODEL_VIEW", parent=model)
    gebouw = api.root.create_entity(f, ifc_class="IfcBuilding", name="Gebouw")
    api.aggregate.assign_object(f, products=[gebouw], relating_object=project)
    bg = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="00 BG")
    v1 = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="01 Verdieping")
    bg.Elevation, v1.Elevation = 0.0, 3000.0  # mm
    api.aggregate.assign_object(f, products=[v1, bg], relating_object=gebouw)
    ruimte = api.root.create_entity(f, ifc_class="IfcSpace", name="Woonkamer")
    api.aggregate.assign_object(f, products=[ruimte], relating_object=v1)
    beton = api.material.add_material(f, name="Beton")

    def wand(naam, container=None, materiaal=beton, geometrie=True):
        el = api.root.create_entity(f, ifc_class="IfcWall", name=naam)
        api.geometry.edit_object_placement(f, product=el, matrix=np.eye(4))
        if geometrie:
            rep = api.geometry.add_wall_representation(f, context=body, length=2.0, height=2.0, thickness=0.1)
            api.geometry.assign_representation(f, product=el, representation=rep)
        if container is not None:
            api.spatial.assign_container(f, products=[el], relating_structure=container)
        if materiaal is not None:
            api.material.assign_material(f, products=[el], type="IfcMaterial", material=materiaal)
        return el

    goed = wand("Goede wand", container=bg)
    zonder_materiaal = wand("Wand zonder materiaal", container=bg, materiaal=None)
    zonder_verdieping = wand("Wand zonder verdieping")
    zonder_geometrie = wand("Wand zonder geometrie", container=bg, geometrie=False)
    in_ruimte = wand("Wand in ruimte", container=ruimte)

    # Spouwmuur met een laagopbouw (layer set): materiaal = naam van de opbouw
    spouw = wand("Spouwmuur", container=bg, materiaal=None)
    opbouw = api.material.add_material_set(f, name="Spouwmuur 300", set_type="IfcMaterialLayerSet")
    for naam, dikte in (("Kalkzandsteen", 100.0), ("Isolatie", 130.0)):
        laag = api.material.add_layer(f, layer_set=opbouw, material=api.material.add_material(f, name=naam))
        laag.LayerThickness = dikte
    api.material.assign_material(f, products=[spouw], type="IfcMaterialLayerSet", material=opbouw)

    f.write(str(pad))
    return {"goed": goed.GlobalId, "zonder_materiaal": zonder_materiaal.GlobalId,
            "zonder_verdieping": zonder_verdieping.GlobalId, "zonder_geometrie": zonder_geometrie.GlobalId,
            "in_ruimte": in_ruimte.GlobalId, "spouw": spouw.GlobalId}


@pytest.fixture(scope="module")
def rommel(tmp_path_factory):
    pad = tmp_path_factory.mktemp("rommel") / "rommelmodel.ifc"
    ids = _rommelmodel(pad)
    return ids, lees_ifc(pad)


def test_rommel_lijsten(rommel):
    ids, model = rommel
    r = model.rapport
    assert [e.global_id for e in r.zonder_materiaal] == [ids["zonder_materiaal"]]
    assert [e.global_id for e in r.zonder_verdieping] == [ids["zonder_verdieping"]]
    assert [e.global_id for e in r.zonder_geometrie] == [ids["zonder_geometrie"]]
    assert r.zonder_materiaal[0].naam == "Wand zonder materiaal"


def test_rommel_verdieping_via_ruimte(rommel):
    """Een element in een ruimte (IfcSpace) hoort bij de verdieping van die ruimte."""
    ids, model = rommel
    assert model.element(ids["in_ruimte"]).verdieping == "01 Verdieping"


def test_rommel_verdiepingen_op_hoogte(rommel):
    _, model = rommel
    assert [(v.naam, v.hoogte, v.aantal_elementen) for v in model.rapport.verdiepingen] == [
        ("00 BG", 0.0, 4), ("01 Verdieping", 3.0, 1)]


def test_rommel_laagopbouw_heet_naar_de_opbouw(rommel):
    ids, model = rommel
    assert model.element(ids["spouw"]).materiaal == "Spouwmuur 300"
