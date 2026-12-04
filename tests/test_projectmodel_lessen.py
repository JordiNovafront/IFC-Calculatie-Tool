"""Fase 1: lessen uit de steekproef op het eerste echte projectmodel (04-12-2026).

Het projectmodel zelf staat niet in de repo (openbaar). Deze tests bouwen de situaties na met
kleine, zelfgemaakte IFC-bestanden:

1. Balken (en funderingsbalken) waarvan de plaatsing niet langs de balk ligt: de lengte moet langs
   de balk zelf gemeten worden (vergelijk: base quantity Length).
2. Elementen met alleen een as (Axis) en hun vorm in onderdelen (IfcBuildingElementPart, bijv. de
   lagen van een wand): niet "zonder geometrie", maar "vorm in onderdelen", met het volume als som.
"""
import importlib

import numpy as np
import pytest

for _m in ("aggregate", "context", "geometry", "project", "root", "spatial", "unit"):
    importlib.import_module(f"ifcopenshell.api.{_m}")
from ifcopenshell import api

from backend.app.ifc.inlezen import lees_ifc
from backend.app.ifc.maten import meet_model


def _basis():
    f = api.project.create_file(version="IFC4")
    project = api.root.create_entity(f, ifc_class="IfcProject", name="Lessen")
    api.unit.assign_unit(f)  # millimeter
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body",
                                   target_view="MODEL_VIEW", parent=model)
    as_ = api.context.add_context(f, context_type="Model", context_identifier="Axis",
                                  target_view="GRAPH_VIEW", parent=model)
    gebouw = api.root.create_entity(f, ifc_class="IfcBuilding", name="Gebouw")
    api.aggregate.assign_object(f, products=[gebouw], relating_object=project)
    bg = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="00 BG")
    api.aggregate.assign_object(f, products=[bg], relating_object=gebouw)
    return f, body, as_, bg


@pytest.fixture(scope="module")
def lessen(tmp_path_factory):
    f, body, as_, bg = _basis()
    ids = {}

    # 1. Balk 6,00 m lang (wereld-x), profiel 0,20 breed x 0,40 hoog, geëxtrudeerd langs de lokale z-as.
    #    Plaatsing: lokale z = wereld-x, lokale x = omhoog, lokale y = wereld -y.
    balk = api.root.create_entity(f, ifc_class="IfcBeam", name="Balk langs lokale z")
    matrix = np.eye(4)
    matrix[:3, 0], matrix[:3, 1], matrix[:3, 2] = (0, 0, 1), (0, -1, 0), (1, 0, 0)
    matrix[:3, 3] = (0.0, 5000.0, 3000.0)
    api.geometry.edit_object_placement(f, product=balk, matrix=matrix)
    profiel = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=400.0, YDim=200.0)
    rep = api.geometry.add_profile_representation(f, context=body, profile=profiel, depth=6.0)
    api.geometry.assign_representation(f, product=balk, representation=rep)
    api.spatial.assign_container(f, products=[balk], relating_structure=bg)
    ids["balk"] = balk.GlobalId

    # 2. Wand met alleen een as, met twee lagen als onderdelen (2,00 x 2,00 m; 0,10 en 0,05 dik).
    wand = api.root.create_entity(f, ifc_class="IfcWall", name="Wand met lagen")
    api.geometry.edit_object_placement(f, product=wand, matrix=np.eye(4))
    api.geometry.assign_representation(f, product=wand, representation=api.geometry.add_axis_representation(
        f, context=as_, axis=[(0.0, 0.0), (2.0, 0.0)]))
    api.spatial.assign_container(f, products=[wand], relating_structure=bg)
    lagen = []
    for i, (naam, dikte, y) in enumerate((("Kalkzandsteen", 0.10, 0.0), ("Isolatie", 0.05, 0.10))):
        laag = api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name=naam)
        m = np.eye(4)
        m[1, 3] = y * 1000.0
        api.geometry.edit_object_placement(f, product=laag, matrix=m)
        api.geometry.assign_representation(f, product=laag, representation=api.geometry.add_wall_representation(
            f, context=body, length=2.0, height=2.0, thickness=dikte))
        lagen.append(laag)
    api.aggregate.assign_object(f, products=lagen, relating_object=wand)
    ids["wand_met_lagen"] = wand.GlobalId

    # 3. Wand met alleen een as en zonder onderdelen: echt zonder vorm.
    los = api.root.create_entity(f, ifc_class="IfcWall", name="Wand met alleen as")
    api.geometry.edit_object_placement(f, product=los, matrix=np.eye(4))
    api.geometry.assign_representation(f, product=los, representation=api.geometry.add_axis_representation(
        f, context=as_, axis=[(0.0, 0.0), (1.0, 0.0)]))
    api.spatial.assign_container(f, products=[los], relating_structure=bg)
    ids["alleen_as"] = los.GlobalId

    pad = tmp_path_factory.mktemp("lessen") / "lessen.ifc"
    f.write(str(pad))
    model = lees_ifc(pad)
    return ids, model, meet_model(model)


def test_balk_lengte_langs_de_balk(lessen):
    ids, _, maten = lessen
    w = maten[ids["balk"]].waarden
    assert w["lengte"] == pytest.approx(6.0, rel=0.01)
    assert w["breedte"] == pytest.approx(0.2, rel=0.01)
    assert w["hoogte"] == pytest.approx(0.4, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(0.48, rel=0.01)


def test_vorm_in_onderdelen_staat_apart_in_het_importrapport(lessen):
    ids, model, _ = lessen
    r = model.rapport
    assert [e.global_id for e in r.zonder_geometrie] == [ids["alleen_as"]]
    assert [e.global_id for e in r.vorm_in_onderdelen] == [ids["wand_met_lagen"]]


def test_volume_van_element_met_onderdelen_is_de_som(lessen):
    ids, _, maten = lessen
    m = maten[ids["wand_met_lagen"]]
    assert m.waarden["volume_bruto"] == pytest.approx(2 * 2 * (0.10 + 0.05), rel=0.01)
    assert any("onderdelen" in w for w in m.waarschuwingen)
