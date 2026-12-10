"""Fase 1: lessen uit de steekproef op het eerste echte projectmodel (04-12-2026).

Het projectmodel zelf staat niet in de repo (openbaar). Deze tests bouwen de situaties na met
kleine, zelfgemaakte IFC-bestanden:

1. Balken (en funderingsbalken) waarvan de plaatsing niet langs de balk ligt: de lengte moet langs
   de balk zelf gemeten worden (vergelijk: base quantity Length).
3. Wanden waarvan het gat van de sparing al in de vorm zelf zit (export als Brep) én die ook een
   IfcOpeningElement hebben: de sparing mag dan niet nog een keer worden afgetrokken.
2. Elementen met alleen een as (Axis) en hun vorm in onderdelen (IfcBuildingElementPart, bijv. de
   lagen van een wand): niet "zonder geometrie", maar "vorm in onderdelen".

Antwoorden Bastiaan (09-12-2026): element in lagen = 1 element (maten van de lagen samen); gat in de
vorm van een vloer = sparing (rand telt niet in de omtrek); zijvlak balk = alleen de zijkanten;
voorzetwand waarvan alleen de afwerkplaat is getekend: wanddikte uit het IFC (regelwerk + plaat).
"""
import importlib

import numpy as np
import pytest

for _m in ("aggregate", "context", "feature", "geometry", "project", "pset", "root", "spatial", "unit"):
    importlib.import_module(f"ifcopenshell.api.{_m}")
from ifcopenshell import api

from backend.app.ifc.inlezen import lees_ifc
from backend.app.ifc.maten import laad_config, meet_model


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


def _rechthoek(f, x0, y0, x1, y1):
    return f.create_entity("IfcPolyline", Points=[
        f.create_entity("IfcCartesianPoint", Coordinates=c) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))])


def _wand_met_gat(f, body, y_mm: float, dikte_mm: float):
    """Wandvorm 10 x 3 m (mm), het gat 1,00 x 1,50 m (borstwering 0,90) zit al in de vorm; van y naar y - dikte."""
    profiel = f.create_entity("IfcArbitraryProfileDefWithVoids", ProfileType="AREA",
                              OuterCurve=_rechthoek(f, 0.0, 0.0, 10000.0, 3000.0),
                              InnerCurves=[_rechthoek(f, 4500.0, 900.0, 5500.0, 2400.0)])
    plek = f.create_entity("IfcAxis2Placement3D",
                           Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, y_mm, 0.0)),
                           Axis=f.create_entity("IfcDirection", DirectionRatios=(0.0, -1.0, 0.0)),
                           RefDirection=f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0)))
    vast = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profiel, Position=plek,
                           ExtrudedDirection=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                           Depth=dikte_mm)
    return f.create_entity("IfcShapeRepresentation", ContextOfItems=body, RepresentationIdentifier="Body",
                           RepresentationType="SweptSolid", Items=[vast])


def _sparing(f, body, element):
    """Sparing 1,00 x 1,50 m bij x 4,5 m, borstwering 0,90 m, steekt aan beide kanten uit (y -0,4 .. 0,1)."""
    opening = api.root.create_entity(f, ifc_class="IfcOpeningElement", name="Sparing raam")
    m = np.eye(4)
    m[:3, 3] = (4.5, -0.4, 0.9)  # meters
    api.geometry.edit_object_placement(f, product=opening, matrix=m)
    api.geometry.assign_representation(f, product=opening, representation=api.geometry.add_wall_representation(
        f, context=body, length=1.0, height=1.5, thickness=0.5))
    api.feature.add_feature(f, feature=opening, element=element)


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
    api.geometry.assign_representation(f, product=wand_gat, representation=_wand_met_gat(f, body, 0.0, 300.0))
    api.spatial.assign_container(f, products=[wand_gat], relating_structure=bg)
    _sparing(f, body, wand_gat)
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

    # 6. Wand in twee lagen (0,20 + 0,10 m) met het gat al in beide lagen, sparing op de wand zelf.
    gelaagd = api.root.create_entity(f, ifc_class="IfcWall", name="Gelaagde wand met sparing")
    api.geometry.edit_object_placement(f, product=gelaagd, matrix=np.eye(4))
    api.geometry.assign_representation(f, product=gelaagd, representation=api.geometry.add_axis_representation(
        f, context=as_, axis=[(0.0, 0.0), (10.0, 0.0)]))
    api.spatial.assign_container(f, products=[gelaagd], relating_structure=bg)
    lagen2 = []
    for naam, y, dikte in (("Binnenblad", 0.0, 200.0), ("Isolatie", -200.0, 100.0)):
        laag = api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name=naam)
        api.geometry.edit_object_placement(f, product=laag, matrix=np.eye(4))
        api.geometry.assign_representation(f, product=laag, representation=_wand_met_gat(f, body, y, dikte))
        lagen2.append(laag)
    api.aggregate.assign_object(f, products=lagen2, relating_object=gelaagd)
    _sparing(f, body, gelaagd)
    ids["gelaagd"] = gelaagd.GlobalId

    # 7. Vloer 10 x 8 x 0,20 m met een gat van 2,00 x 1,00 m in de vorm zelf (geen IfcOpeningElement).
    vloer_gat = api.root.create_entity(f, ifc_class="IfcSlab", name="Vloer met gat")
    api.geometry.edit_object_placement(f, product=vloer_gat, matrix=np.eye(4))
    profiel_v = f.create_entity("IfcArbitraryProfileDefWithVoids", ProfileType="AREA",
                                OuterCurve=_rechthoek(f, 0.0, 0.0, 10000.0, 8000.0),
                                InnerCurves=[_rechthoek(f, 3000.0, 3000.0, 5000.0, 4000.0)])
    vast_v = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profiel_v,
                             Position=f.create_entity("IfcAxis2Placement3D", Location=f.create_entity(
                                 "IfcCartesianPoint", Coordinates=(0.0, 0.0, -200.0))),
                             ExtrudedDirection=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                             Depth=200.0)
    api.geometry.assign_representation(f, product=vloer_gat, representation=f.create_entity(
        "IfcShapeRepresentation", ContextOfItems=body, RepresentationIdentifier="Body",
        RepresentationType="SweptSolid", Items=[vast_v]))
    api.spatial.assign_container(f, products=[vloer_gat], relating_structure=bg)
    ids["vloer_gat"] = vloer_gat.GlobalId

    # 8. Voorzetwand: alleen de afwerkplaat (18 mm) is getekend, de wand is 60 mm (regelwerk + plaat).
    voorzet = api.root.create_entity(f, ifc_class="IfcWall", name="Voorzetwand")
    api.geometry.edit_object_placement(f, product=voorzet, matrix=np.eye(4))
    api.geometry.assign_representation(f, product=voorzet, representation=api.geometry.add_wall_representation(
        f, context=body, length=3.0, height=2.5, thickness=0.018))
    api.spatial.assign_container(f, products=[voorzet], relating_structure=bg)
    qto = api.pset.add_qto(f, product=voorzet, name="Qto_WallBaseQuantities")
    api.pset.edit_qto(f, qto=qto, properties={"Width": 60.0, "Length": 3000.0, "Height": 2500.0})
    ids["voorzetwand"] = voorzet.GlobalId

    # 9. Vloer in twee lagen (beton 0,20 + afwerking 0,05) met een gat van 2,00 x 1,00 m door beide lagen.
    vloer_lagen = api.root.create_entity(f, ifc_class="IfcSlab", name="Vloer in lagen met gat")
    api.geometry.edit_object_placement(f, product=vloer_lagen, matrix=np.eye(4))
    api.spatial.assign_container(f, products=[vloer_lagen], relating_structure=bg)
    lagen3 = []
    for naam, z, dikte in (("Beton", -250.0, 200.0), ("Afwerking", -50.0, 50.0)):
        laag = api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name=naam)
        api.geometry.edit_object_placement(f, product=laag, matrix=np.eye(4))
        prof = f.create_entity("IfcArbitraryProfileDefWithVoids", ProfileType="AREA",
                               OuterCurve=_rechthoek(f, 20000.0, 0.0, 30000.0, 8000.0),
                               InnerCurves=[_rechthoek(f, 23000.0, 3000.0, 25000.0, 4000.0)])
        vast = f.create_entity("IfcExtrudedAreaSolid", SweptArea=prof,
                               Position=f.create_entity("IfcAxis2Placement3D", Location=f.create_entity(
                                   "IfcCartesianPoint", Coordinates=(0.0, 0.0, z))),
                               ExtrudedDirection=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                               Depth=dikte)
        api.geometry.assign_representation(f, product=laag, representation=f.create_entity(
            "IfcShapeRepresentation", ContextOfItems=body, RepresentationIdentifier="Body",
            RepresentationType="SweptSolid", Items=[vast]))
        lagen3.append(laag)
    api.aggregate.assign_object(f, products=lagen3, relating_object=vloer_lagen)
    ids["vloer_lagen"] = vloer_lagen.GlobalId

    # 10. Spouwmuur 4,00 x 3,00 m: binnenblad 0,10, spouw 0,05 (niet getekend), buitenblad 0,10.
    spouw = api.root.create_entity(f, ifc_class="IfcWall", name="Spouwmuur")
    api.geometry.edit_object_placement(f, product=spouw, matrix=np.eye(4))
    api.spatial.assign_container(f, products=[spouw], relating_structure=bg)
    lagen4 = []
    for naam, y in (("Binnenblad", 20.0), ("Buitenblad", 20.15)):
        laag = api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name=naam)
        m = np.eye(4)
        m[1, 3] = y  # meters
        api.geometry.edit_object_placement(f, product=laag, matrix=m)
        api.geometry.assign_representation(f, product=laag, representation=api.geometry.add_wall_representation(
            f, context=body, length=4.0, height=3.0, thickness=0.10))
        lagen4.append(laag)
    api.aggregate.assign_object(f, products=lagen4, relating_object=spouw)
    ids["spouwmuur"] = spouw.GlobalId

    # 11. Kozijn 1,00 x 1,50 m (OverallWidth/Height) waarvan de vorm 1,20 x 1,60 m is (bijv. waterslag).
    raam = api.root.create_entity(f, ifc_class="IfcWindow", name="Raam met waterslag")
    raam.OverallWidth, raam.OverallHeight = 1000.0, 1500.0
    m = np.eye(4)
    m[:3, 3] = (0.0, 30.0, 0.0)  # meters
    api.geometry.edit_object_placement(f, product=raam, matrix=m)
    api.geometry.assign_representation(f, product=raam, representation=api.geometry.add_wall_representation(
        f, context=body, length=1.2, height=1.6, thickness=0.2))
    api.spatial.assign_container(f, products=[raam], relating_structure=bg)
    ids["raam_waterslag"] = raam.GlobalId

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
    assert {e.global_id for e in r.vorm_in_onderdelen} == {
        ids["wand_met_lagen"], ids["gelaagd"], ids["vloer_lagen"], ids["spouwmuur"]}


def test_element_in_lagen_is_een_element(lessen):
    """Bastiaan (09-12-2026): een element in lagen telt als 1 element. Het raakvlak tussen de lagen telt niet."""
    ids, _, maten = lessen
    m = maten[ids["wand_met_lagen"]]
    w = m.waarden
    assert w["volume_bruto"] == pytest.approx(2 * 2 * (0.10 + 0.05), rel=0.01)
    assert (w["lengte"], w["hoogte"], w["dikte"]) == pytest.approx((2.0, 2.0, 0.15), rel=0.01)
    assert w["zijvlak_bruto_per_zijde"] == pytest.approx(4.0, rel=0.01)
    assert w["totaal_oppervlak_bruto"] == pytest.approx(2 * 4.0 + 4 * 2.0 * 0.15, rel=0.01)
    assert any("lagen" in x for x in m.waarschuwingen)


def test_lagen_tellen_niet_los(lessen):
    ids, model, _ = lessen
    lagen = [e for e in model.elementen if e.onderdeel_van == ids["wand_met_lagen"]]
    assert {e.naam for e in lagen} == {"Kalkzandsteen", "Isolatie"}
    r = model.rapport
    assert "IfcBuildingElementPart" not in r.per_klasse
    assert r.aantal_onderdelen == 8  # 2 + 2 + 2 + 2 lagen
    assert r.aantal_elementen == len([e for e in model.elementen if e.onderdeel_van is None])


def test_gelaagde_wand_met_sparing(lessen):
    ids, _, maten = lessen
    m = maten[ids["gelaagd"]]
    w = m.waarden
    assert len(m.sparingen) == 1 and m.sparingen[0].oppervlak == pytest.approx(1.5, rel=0.01)
    assert w["dikte"] == pytest.approx(0.30, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(9.0, rel=0.01)
    assert w["volume_netto"] == pytest.approx(8.55, rel=0.01)
    assert w["zijvlak_bruto_per_zijde"] == pytest.approx(30.0, rel=0.01)
    assert w["zijvlak_netto_per_zijde"] == pytest.approx(28.5, rel=0.01)


def test_gat_in_vloer_telt_als_sparing_omtrek_zonder_gat(lessen):
    """Bastiaan (09-12-2026): een gat in de vloer telt als sparing; de rand van het gat hoort niet bij de omtrek."""
    ids, _, maten = lessen
    m = maten[ids["vloer_gat"]]
    w = m.waarden
    assert len(m.sparingen) == 1
    s = m.sparingen[0]
    assert s.oppervlak == pytest.approx(2.0, rel=0.01)
    assert s.dagkanten == pytest.approx(6.0 * 0.2, rel=0.01)
    assert w["bovenvlak"] == pytest.approx(80.0, rel=0.01)
    assert w["bovenvlak_netto"] == pytest.approx(78.0, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(16.0, rel=0.01)
    assert w["volume_netto"] == pytest.approx(15.6, rel=0.01)
    assert w["omtrek"] == pytest.approx(36.0, rel=0.01)
    assert w["zijvlak_rondom"] == pytest.approx(36.0 * 0.2, rel=0.01)
    boven = [v for v in m.vlakken if v.normaal[2] > 0.999 and v.bruto > 0]
    assert len(boven) == 1 and boven[0].bruto == pytest.approx(80.0, rel=0.01)
    assert boven[0].netto == pytest.approx(78.0, rel=0.01)


def test_vloer_in_lagen_met_gat_door_alle_lagen(lessen):
    ids, _, maten = lessen
    m = maten[ids["vloer_lagen"]]
    w = m.waarden
    assert len(m.sparingen) == 1 and m.sparingen[0].oppervlak == pytest.approx(2.0, rel=0.01)
    assert w["dikte"] == pytest.approx(0.25, rel=0.01)
    assert w["bovenvlak"] == pytest.approx(80.0, rel=0.01)
    assert w["bovenvlak_netto"] == pytest.approx(78.0, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(80 * 0.25, rel=0.01)
    assert w["volume_netto"] == pytest.approx(78 * 0.25, rel=0.01)
    assert w["omtrek"] == pytest.approx(36.0, rel=0.01)


def test_spouwmuur_zijvlak_alleen_buitenkanten(lessen):
    """Bij een spouwmuur tellen de vlakken aan de spouw niet als zijvlak."""
    ids, _, maten = lessen
    w = maten[ids["spouwmuur"]].waarden
    assert w["zijvlak_bruto_per_zijde"] == pytest.approx(12.0, rel=0.01)
    assert w["dikte"] == pytest.approx(0.25, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(2 * 4 * 3 * 0.10, rel=0.01)


def test_voorzetwand_rekent_met_wanddikte_uit_ifc(lessen):
    """Bastiaan (09-12-2026): alleen de afwerkplaat is getekend; de wand is 60 mm (regelwerk + plaat)."""
    ids, _, maten = lessen
    m = maten[ids["voorzetwand"]]
    w = m.waarden
    assert w["dikte"] == pytest.approx(0.06, rel=0.01)
    assert w["zijvlak_bruto_per_zijde"] == pytest.approx(7.5, rel=0.01)
    assert w["volume_bruto"] == pytest.approx(7.5 * 0.06, rel=0.01)
    assert any("60 mm" in x for x in m.waarschuwingen)
    assert any("eenzijdig" in x for x in m.waarschuwingen)  # Bastiaan: voorzetwand in m2 eenzijdig


def test_balk_alleen_zijkanten(lessen):
    """Bastiaan (09-12-2026): zijvlak van een balk = alleen de zijkanten (niet rondom zoals OuterSurfaceArea)."""
    ids, _, maten = lessen
    w = maten[ids["balk"]].waarden
    assert "zijvlak_rondom" not in w
    assert w["zijvlak_zijkanten"] == pytest.approx(2 * 0.4 * 6.0, rel=0.01)
    assert "zijvlak_zijkanten" not in laad_config()["base_quantities"]["balk"]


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


def test_kozijn_met_uitstekend_deel_houdt_kozijnmaat(lessen):
    """Jordi (10-12-2026, naar eigen inzicht): waterslag/vensterbank telt niet mee in de kozijnmaat; wel een melding."""
    ids, _, maten = lessen
    m = maten[ids["raam_waterslag"]]
    assert (m.waarden["breedte"], m.waarden["hoogte"]) == pytest.approx((1.0, 1.5))
    assert any("groter dan de kozijnmaat" in x for x in m.waarschuwingen)
