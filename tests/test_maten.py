"""Fase 1, stap 1b: maten per element (rekenregels), opgegeven sparingen en base quantities.

Uitgangspunt van Bastiaan (02-12-2026): voorlopig overal bruto; netto = bruto min de opgegeven
sparingen. Alle waarden van het testmodel moeten binnen 1 % van tests/verwacht.json liggen, voor
IFC4, IFC2x3 en het 30 graden gedraaide model.
"""
import shutil

import numpy as np
import pytest

import ifcopenshell

from backend.app.ifc.inlezen import lees_ifc
from backend.app.ifc.maten import controle_netto, meet_model, som_3d_blok

BESTANDEN = ["IFC4", "IFC2X3", "IFC4_GEDRAAID"]

MATEN = {
    "betonwand": ["lengte", "hoogte", "dikte", "volume_bruto", "volume_netto", "zijvlak_bruto_per_zijde",
                  "zijvlak_netto_per_zijde", "bovenvlak", "totaal_oppervlak_bruto", "totaal_oppervlak_netto"],
    "kalkzandsteenwand": ["lengte", "hoogte", "dikte", "volume_bruto", "volume_netto", "zijvlak_bruto_per_zijde",
                          "zijvlak_netto_per_zijde", "bovenvlak", "totaal_oppervlak_bruto", "totaal_oppervlak_netto"],
    "betonvloer": ["lengte", "breedte", "dikte", "volume_bruto", "volume_netto", "bovenvlak", "bovenvlak_netto",
                   "zijvlak_rondom", "omtrek", "totaal_oppervlak_bruto", "totaal_oppervlak_netto"],
    "betonkolom": ["lengte", "breedte", "hoogte", "volume_bruto", "volume_netto", "zijvlak_rondom", "bovenvlak",
                   "totaal_oppervlak_bruto", "totaal_oppervlak_netto"],
    "houten_kozijn": ["aantal", "breedte", "hoogte", "oppervlak", "omtrek", "volume_bruto"],
}


@pytest.fixture(scope="module", params=BESTANDEN)
def gemeten(request, root, verwacht):
    model = lees_ifc(root / verwacht["testmodel"]["bestanden"][request.param])
    return request.param, meet_model(model)


@pytest.mark.parametrize("sleutel,maat", [(s, m) for s, maten in MATEN.items() for m in maten])
def test_maat_binnen_1_procent(gemeten, verwacht, sleutel, maat):
    _, maten = gemeten
    v = verwacht["testmodel"]["elementen"][sleutel]
    waarde = maten[v["global_id"]].waarden[maat]
    assert waarde == pytest.approx(v[maat], rel=verwacht["tolerantie_procent"] / 100), f"{sleutel}.{maat}"


def test_soorten(gemeten, verwacht):
    _, maten = gemeten
    el = verwacht["testmodel"]["elementen"]
    soort = {s: maten[el[s]["global_id"]].soort for s in MATEN}
    assert soort == {"betonwand": "wand", "kalkzandsteenwand": "wand", "betonvloer": "vloer",
                     "betonkolom": "kolom", "houten_kozijn": "kozijn"}


def test_eenheden(gemeten, verwacht):
    _, maten = gemeten
    w = maten[verwacht["testmodel"]["elementen"]["betonwand"]["global_id"]]
    assert (w.eenheden["volume_bruto"], w.eenheden["zijvlak_bruto_per_zijde"], w.eenheden["lengte"]) == ("m3", "m2", "m")
    k = maten[verwacht["testmodel"]["elementen"]["houten_kozijn"]["global_id"]]
    assert (k.eenheden["aantal"], k.eenheden["omtrek"]) == ("st", "m1")


def test_opgegeven_sparing_in_betonwand(gemeten, verwacht):
    _, maten = gemeten
    tm = verwacht["testmodel"]
    w = maten[tm["elementen"]["betonwand"]["global_id"]]
    sp = tm["sparingen"]["raamsparing"]
    assert len(w.sparingen) == 1
    s = w.sparingen[0]
    assert s.global_id == sp["global_id"]
    assert (s.breedte, s.hoogte, s.oppervlak, s.volume, s.dagkanten) == pytest.approx(
        (sp["breedte"], sp["hoogte"], sp["oppervlak"], sp["volume_in_wand"], sp["dagkanten"]), rel=0.01)
    assert s.gevuld_met == tm["elementen"]["houten_kozijn"]["naam"]


def test_netto_klopt_met_geometrie(gemeten):
    """Netto 'bruto min sparingen' komt overeen met de geometrie mét sparingen: geen waarschuwingen."""
    _, maten = gemeten
    assert all(not m.waarschuwingen for m in maten.values()), {g: m.waarschuwingen for g, m in maten.items()}


def test_base_quantities_zonder_afwijking(gemeten, verwacht):
    _, maten = gemeten
    w = maten[verwacht["testmodel"]["elementen"]["betonwand"]["global_id"]]
    per_maat = {v.maat: v for v in w.vergelijking}
    assert per_maat["volume_netto"].ifc_naam == "NetVolume"
    assert per_maat["volume_netto"].ifc_waarde == pytest.approx(8.55)
    for v in w.vergelijking:
        assert v.afwijking_procent == pytest.approx(0.0, abs=0.01), v
    k = maten[verwacht["testmodel"]["elementen"]["houten_kozijn"]["global_id"]]
    assert {v.maat for v in k.vergelijking} == {"breedte", "hoogte", "oppervlak", "omtrek"}


def test_3d_blok(gemeten, verwacht):
    _, maten = gemeten
    el = verwacht["testmodel"]["elementen"]
    blok = som_3d_blok([maten[el[s]["global_id"]] for s in ("betonwand", "betonvloer", "betonkolom")])
    f1 = verwacht["testmodel"]["fase_1"]
    assert blok["bruto"] == pytest.approx(f1["3d_blok_wand_vloer_kolom_bruto_m3"], rel=0.01)
    assert blok["netto"] == pytest.approx(f1["3d_blok_wand_vloer_kolom_netto_m3"], rel=0.01)


def test_afwijkende_base_quantity_wordt_gemeld(tmp_path, root, verwacht):
    """NetVolume in het IFC 5 % te hoog: de vergelijking toont +5,0 %."""
    kopie = tmp_path / "afwijkend.ifc"
    shutil.copy(root / verwacht["testmodel"]["bestanden"]["IFC4"], kopie)
    f = ifcopenshell.open(str(kopie))
    wand_id = verwacht["testmodel"]["elementen"]["betonwand"]["global_id"]
    for rel in f.by_guid(wand_id).IsDefinedBy:
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.is_a("IfcElementQuantity"):
            for q in rel.RelatingPropertyDefinition.Quantities:
                if q.Name == "NetVolume":
                    q.VolumeValue = 8.55 * 1.05
    f.write(str(kopie))
    maten = meet_model(lees_ifc(kopie))
    netto = next(v for v in maten[wand_id].vergelijking if v.maat == "volume_netto")
    assert netto.afwijking_procent == pytest.approx(5.0, abs=0.01)


def test_ontbrekende_base_quantities_en_geometrie(tmp_path):
    """Element zonder geometrie of base quantities: geen crash, wel een duidelijke melding."""
    import importlib

    import numpy as np
    for m in ("context", "geometry", "project", "root", "unit"):
        importlib.import_module(f"ifcopenshell.api.{m}")
    from ifcopenshell import api

    f = api.project.create_file(version="IFC4")
    api.root.create_entity(f, ifc_class="IfcProject", name="Kaal")
    api.unit.assign_unit(f)
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body",
                                   target_view="MODEL_VIEW", parent=model)
    met = api.root.create_entity(f, ifc_class="IfcWall", name="Wand zonder base quantities")
    api.geometry.edit_object_placement(f, product=met, matrix=np.eye(4))
    rep = api.geometry.add_wall_representation(f, context=body, length=4.0, height=2.5, thickness=0.2)
    api.geometry.assign_representation(f, product=met, representation=rep)
    zonder = api.root.create_entity(f, ifc_class="IfcWall", name="Wand zonder geometrie")
    pad = tmp_path / "kaal.ifc"
    f.write(str(pad))

    maten = meet_model(lees_ifc(pad))
    m = maten[met.GlobalId]
    assert m.waarden["volume_bruto"] == pytest.approx(2.0)
    assert m.vergelijking and all(v.ifc_waarde is None and v.afwijking_procent is None for v in m.vergelijking)
    z = maten[zonder.GlobalId]
    assert z.waarden == {} and any("geen geometrie" in w for w in z.waarschuwingen)


def test_controle_netto_waarschuwt_bij_verschil():
    assert controle_netto(8.55, 8.55) is None
    melding = controle_netto(8.55, 8.20)
    assert melding and "4,3 %" in melding


def test_vlakken_betonwand_bruto_netto(gemeten, verwacht):
    """Vlak meten (Bastiaan, 04-12-2026: sparingen apart): per vlak bruto (zonder sparingen) en netto."""
    _, maten = gemeten
    w = maten[verwacht["testmodel"]["elementen"]["betonwand"]["global_id"]]
    zijvlakken = [v for v in w.vlakken if v.bruto == pytest.approx(30.0, rel=0.01)]
    assert len(zijvlakken) == 2
    assert all(v.netto == pytest.approx(28.5, rel=0.01) for v in zijvlakken)
    # de twee zijvlakken kijken tegenover elkaar
    assert np.dot(zijvlakken[0].normaal, zijvlakken[1].normaal) == pytest.approx(-1.0, abs=1e-3)
    boven = [v for v in w.vlakken if v.normaal[2] > 0.999 and v.bruto > 0]  # borstwering in de sparing: bruto 0
    assert len(boven) == 1 and boven[0].bruto == pytest.approx(3.0, rel=0.01) and boven[0].netto == pytest.approx(3.0, rel=0.01)


def test_vlakken_vloer_zonder_sparing(gemeten, verwacht):
    _, maten = gemeten
    v = maten[verwacht["testmodel"]["elementen"]["betonvloer"]["global_id"]]
    boven = [x for x in v.vlakken if x.normaal[2] > 0.999]
    assert len(boven) == 1 and boven[0].bruto == pytest.approx(80.0, rel=0.01) == boven[0].netto


def test_kozijnmaat_buitenste_maat():
    """Bastiaan (09-12-2026): voor kozijnen de buitenste maten aanhouden."""
    from backend.app.ifc.maten import buitenmaat_kozijn
    assert buitenmaat_kozijn(1.684, 1.665, 1.9) == pytest.approx(1.684)  # OverallWidth groter
    assert buitenmaat_kozijn(1.665, 1.684, 1.9) == pytest.approx(1.684)  # base quantity groter
    assert buitenmaat_kozijn(None, 1.5, 1.9) == pytest.approx(1.5)
    assert buitenmaat_kozijn(None, None, 1.9) == pytest.approx(1.9)  # niets in het IFC: getekende vorm
