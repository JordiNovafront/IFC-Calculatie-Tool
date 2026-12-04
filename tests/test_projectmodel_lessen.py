"""Fase 1: lessen uit de steekproef op het eerste echte projectmodel (04-12-2026).

Het projectmodel zelf staat niet in de repo (openbaar). Deze tests bouwen de situaties na met
kleine, zelfgemaakte IFC-bestanden:

1. Balken (en funderingsbalken) waarvan de plaatsing niet langs de balk ligt: de lengte moet langs
   de balk zelf gemeten worden (vergelijk: base quantity Length).
3. Wanden waarvan het gat van de sparing al in de vorm zelf zit (export als Brep) én die ook een
   IfcOpeningElement hebben: de sparing mag dan niet nog een keer worden afgetrokken.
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
    matrix[:3, 3] = (0.0, 5.0, 3.0)  # meters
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
        m[1, 3] = y  # meters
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

    # 4. Wand 10 x 3 x 0,30 m met het gat (1,00 x 1,50 m, borstwering 0,90) al in de vorm, plus een sparing.
    wand_gat = api.root.create_entity(f, ifc_class="IfcWall", name="Wand met gat in de vorm")
    api.geometry.edit_object_placement(f, product=wand_gat, matrix=np.eye(4))
    rechthoek = lambda x0, y0, x1, y1: f.create_entity("IfcPolyline", Points=[
        f.create_entity("IfcCartesianPoint", Coordinates=c) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))])
    profiel_gat = f.create_entity("IfcArbitraryProfileDefWithVoids", ProfileType="AREA",
                                  OuterCurve=rechthoek(0.0, 0.0, 10000.0, 3000.0),
                                  InnerCurves=[rechthoek(4500.0, 900.0, 5500.0, 2400.0)])
    plek = f.create_entity("IfcAxis2Placement3D",
                           Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)),
                           Axis=f.create_entity("IfcDirection", DirectionRatios=(0.0, -1.0, 0.0)),
                           RefDirection=f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0)))
    vast = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profiel_gat, Position=plek,
                           ExtrudedDirection=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                           Depth=300.0)
    rep_gat = f.create_entity("IfcShapeRepresentation", ContextOfItems=body, RepresentationIdentifier="Body",
                              RepresentationType="SweptSolid", Items=[vast])
    api.geometry.assign_representation(f, product=wand_gat, representation=rep_gat)
    api.spatial.assign_container(f, products=[wand_gat], relating_structure=bg)
    importlib.import_module("ifcopenshell.api.feature")
    opening = api.root.create_entity(f, ifc_class="IfcOpeningElement", name="Sparing raam")
    m = np.eye(4)
    m[:3, 3] = (4.5, -0.4, 0.9)  # meters
    api.geometry.edit_object_placement(f, product=opening, matrix=m)
    api.geometry.assign_representation(f, product=opening, representation=api.geometry.add_wall_representation(
        f, context=body, length=1.0, height=1.5, thickness=0.5))
    api.feature.add_feature(f, feature=opening, element=wand_gat)
    ids["wand_gat_in_vorm"] = wand_gat.GlobalId

    # 5. Schuin dak: plaat 10 x 8 m, 0,20 dik, 30 graden gekanteld (om de x-as).
    dak = api.root.create_entity(f, ifc_class="IfcSlab", name="Schuin dak")
    hoek = np.radians(30)
    m = np.eye(4)
    m[:3, :3] = [[1, 0, 0], [0, np.cos(hoek), -np.sin(hoek)], [0, np.sin(hoek), np.cos(hoek)]]
    api.geometry.edit_object_placement(f, product=dak, matrix=m)
    api.geometry.assign_representation(f, product=dak, representation=api.geometry.add_slab_representation(
        f, context=body, depth=0.2, polyline=[(0.0, 0.0), (10.0, 0.0), (10.0, 8.0), (0.0, 8.0)]))
    api.spatial.assign_container(f, products=[dak], relating_structure=bg)
    ids["schuin_dak"] = dak.GlobalId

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


def test_gat_al_in_de_vorm_wordt_niet_dubbel_afgetrokken(lessen):
    ids, _, maten = lessen
    m = maten[ids["wand_gat_in_vorm"]]
    w = m.waarden
    assert len(m.sparingen) == 1 and m.sparingen[0].oppervlak == pytest.approx(1.5, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(9.0, rel=0.01)
    assert w["volume_netto"] == pytest.approx(8.55, rel=0.01)
    assert w["zijvlak_bruto_per_zijde"] == pytest.approx(30.0, rel=0.01)
    assert w["zijvlak_netto_per_zijde"] == pytest.approx(28.5, rel=0.01)
    assert w["totaal_oppervlak_bruto"] == pytest.approx(67.8, rel=0.01)
    assert w["totaal_oppervlak_netto"] == pytest.approx(66.3, rel=0.01)
    assert any("al in de vorm" in x for x in m.waarschuwingen)
    assert not any("wijkt" in x for x in m.waarschuwingen)
    zij = [v for v in m.vlakken if v.netto == pytest.approx(28.5, rel=0.01)]
    assert len(zij) == 2 and all(v.bruto == pytest.approx(30.0, rel=0.01) for v in zij)


def test_dikte_schuin_dak_loodrecht_op_het_dakvlak(lessen):
    ids, _, maten = lessen
    w = maten[ids["schuin_dak"]].waarden
    assert w["volume_bruto"] == pytest.approx(16.0, rel=0.01)
    assert w["bovenvlak"] == pytest.approx(80.0, rel=0.01)
    assert w["dikte"] == pytest.approx(0.20, rel=0.01)
