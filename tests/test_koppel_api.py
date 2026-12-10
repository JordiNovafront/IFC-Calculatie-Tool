"""Fase 2c/2d: projecten, modelversies en koppelingen via de API.

Handmatig wint altijd van automatisch en blijft bewaard na een herstart en bij een nieuwe modelversie.
"""
import importlib
import json

import pytest
from fastapi.testclient import TestClient

import ifcopenshell

for _m in ("root", "spatial"):
    importlib.import_module(f"ifcopenshell.api.{_m}")
from ifcopenshell import api


def _app(map_, monkeypatch):
    monkeypatch.setenv("IFC_PROJECTEN_MAP", str(map_))
    from backend.app.main import maak_app

    return TestClient(maak_app())


def _upload(client, pad, project_id=None):
    url = f"/api/modellen?bestandsnaam={pad.name}" + (f"&project_id={project_id}" if project_id else "")
    r = client.post(url, content=pad.read_bytes(), headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def omgeving(tmp_path, monkeypatch, root, verwacht):
    map_ = tmp_path / "projecten"
    client = _app(map_, monkeypatch)
    data = _upload(client, root / verwacht["testmodel"]["bestanden"]["IFC4"])
    ids = {naam: e["global_id"] for naam, e in verwacht["testmodel"]["elementen"].items()}
    return client, data, ids, map_, monkeypatch


def _koppelingen(client, model_id):
    r = client.get(f"/api/modellen/{model_id}/koppelingen")
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_zonder_project_maakt_project_met_een_versie(omgeving):
    client, data, *_ = omgeving
    assert data["project_id"]
    projecten = client.get("/api/projecten").json()
    assert len(projecten) == 1
    assert projecten[0]["naam"] == "testmodel_ifc4"
    assert [v["model_id"] for v in projecten[0]["versies"]] == [data["model_id"]]
    assert data["versievergelijking"]["vorige"] is None


def test_project_aanmaken(omgeving):
    client, *_ = omgeving
    r = client.post("/api/projecten", json={"naam": "Nieuwbouw school"})
    assert r.status_code == 200 and r.json()["naam"] == "Nieuwbouw school"
    assert {p["naam"] for p in client.get("/api/projecten").json()} == {"testmodel_ifc4", "Nieuwbouw school"}


def test_testmodel_automatisch_gekoppeld(omgeving):
    client, data, ids, *_ = omgeving
    k = _koppelingen(client, data["model_id"])
    assert len(k["status"]) == 5 and set(k["status"].values()) == {"automatisch"}
    assert len([x for x in k["koppelingen"] if x["global_id"] == ids["betonwand"]]) >= 3
    assert k["meldingen"] == []


def test_calculatieregels_en_meetwijzen(omgeving):
    client, *_ = omgeving
    r = client.get("/api/calculatieregels").json()
    regel = next(x for x in r["regels"] if x["id"] == "21.05")
    assert regel["titel"] == "Traditionele bekisting"
    assert [h["naam"] for h in regel["hoeveelheden"]][:3] == ["tot. M1", "tot. M2", "beton"]
    assert {"naam": "volume_netto", "eenheid": "m3"}.items() <= next(
        m for m in r["meetwijzen"] if m["naam"] == "volume_netto").items()


def test_handmatig_toevoegen_wint_en_blijft_na_herstart(omgeving):
    client, data, ids, map_, monkeypatch = omgeving
    kzs = ids["kalkzandsteenwand"]
    r = client.post(f"/api/modellen/{data['model_id']}/koppelingen/toevoegen", json={
        "global_ids": [kzs], "calculatieregel_id": "22.25", "hoeveelheidskolom": None,
        "meetwijze": "zijvlak_bruto_per_zijde"})
    assert r.status_code == 200, r.text
    k = r.json()
    assert k["status"][kzs] == "handmatig"
    van = {(x["calculatieregel_id"], x["bron"]) for x in k["koppelingen"] if x["global_id"] == kzs}
    assert van == {("22.03", "handmatig"), ("22.25", "handmatig")}  # automatische overgenomen + nieuwe

    client2 = _app(map_, monkeypatch)  # herstart
    k2 = _koppelingen(client2, data["model_id"])
    assert k2["status"][kzs] == "handmatig"
    assert {x["calculatieregel_id"] for x in k2["koppelingen"] if x["global_id"] == kzs} == {"22.03", "22.25"}


def test_verwijderen_en_terug_naar_automatisch(omgeving):
    client, data, ids, *_ = omgeving
    wand, mid = ids["betonwand"], data["model_id"]
    voor = [x for x in _koppelingen(client, mid)["koppelingen"] if x["global_id"] == wand]
    beton = next(x for x in voor if x["meetwijze"] == "volume_netto")
    r = client.post(f"/api/modellen/{mid}/koppelingen/verwijderen", json={
        "global_ids": [wand], "calculatieregel_id": "21.05", "hoeveelheidskolom": beton["hoeveelheidskolom"]})
    assert r.status_code == 200, r.text
    na = [x for x in r.json()["koppelingen"] if x["global_id"] == wand]
    assert len(na) == len(voor) - 1 and r.json()["status"][wand] == "handmatig"
    r = client.post(f"/api/modellen/{mid}/koppelingen/automatisch", json={"global_ids": [wand]})
    assert r.json()["status"][wand] == "automatisch"
    assert len([x for x in r.json()["koppelingen"] if x["global_id"] == wand]) == len(voor)


def test_alles_verwijderen_geeft_handmatig_zonder_koppelingen(omgeving):
    client, data, ids, *_ = omgeving
    kolom, mid = ids["betonkolom"], data["model_id"]
    for x in [x for x in _koppelingen(client, mid)["koppelingen"] if x["global_id"] == kolom]:
        client.post(f"/api/modellen/{mid}/koppelingen/verwijderen", json={
            "global_ids": [kolom], "calculatieregel_id": x["calculatieregel_id"],
            "hoeveelheidskolom": x["hoeveelheidskolom"]})
    k = _koppelingen(client, mid)
    # bewust niets: valt niet terug op automatisch; telt niet mee ("niet gekoppeld") maar is wel handmatig
    assert k["status"][kolom] == "niet gekoppeld"
    assert kolom in k["handmatig"]
    assert not [x for x in k["koppelingen"] if x["global_id"] == kolom]


def test_foute_koppeling_wordt_geweigerd(omgeving):
    client, data, ids, *_ = omgeving
    url = f"/api/modellen/{data['model_id']}/koppelingen/toevoegen"
    basis = {"global_ids": [ids["betonwand"]], "calculatieregel_id": "22.03", "hoeveelheidskolom": None}
    r = client.post(url, json={**basis, "meetwijze": "volume_netto"})  # m3 in een m2-regel
    assert r.status_code == 400 and "m3" in r.json()["detail"]
    r = client.post(url, json={**basis, "calculatieregel_id": "99.99", "meetwijze": "volume_netto"})
    assert r.status_code == 400
    r = client.post(url, json={**basis, "global_ids": ["bestaatniet"], "meetwijze": "zijvlak_bruto_per_zijde"})
    assert r.status_code == 400
    assert _koppelingen(client, data["model_id"])["status"][ids["betonwand"]] == "automatisch"


def test_meerdere_elementen_tegelijk(omgeving):
    client, data, ids, *_ = omgeving
    beide = [ids["betonwand"], ids["kalkzandsteenwand"]]
    r = client.post(f"/api/modellen/{data['model_id']}/koppelingen/toevoegen", json={
        "global_ids": beide, "calculatieregel_id": "22.29", "hoeveelheidskolom": None,
        "meetwijze": "zijvlak_bruto_per_zijde"})
    k = r.json()
    assert all(k["status"][g] == "handmatig" for g in beide)
    assert all(any(x["global_id"] == g and x["calculatieregel_id"] == "22.29" for x in k["koppelingen"])
               for g in beide)


def test_nieuwe_modelversie_behoudt_handmatig(omgeving, tmp_path):
    client, data, ids, *_ = omgeving
    kzs = ids["kalkzandsteenwand"]
    client.post(f"/api/modellen/{data['model_id']}/koppelingen/toevoegen", json={
        "global_ids": [kzs], "calculatieregel_id": "22.25", "hoeveelheidskolom": None,
        "meetwijze": "zijvlak_bruto_per_zijde"})
    client.post(f"/api/modellen/{data['model_id']}/koppelingen/toevoegen", json={
        "global_ids": [ids["betonkolom"]], "calculatieregel_id": "21.13", "hoeveelheidskolom": None,
        "meetwijze": "zijvlak_rondom"})

    # versie 2: zonder kolom, met een nieuwe wand (zonder materiaal)
    versie1 = next((tmp_path / "projecten").rglob("testmodel_ifc4.ifc"))
    f = ifcopenshell.open(str(versie1))
    api.root.remove_product(f, product=f.by_guid(ids["betonkolom"]))
    nieuw = api.root.create_entity(f, ifc_class="IfcWall", name="Nieuwe wand")
    api.spatial.assign_container(f, products=[nieuw], relating_structure=f.by_type("IfcBuildingStorey")[0])
    pad2 = tmp_path / "testmodel_v2.ifc"
    f.write(str(pad2))

    data2 = _upload(client, pad2, project_id=data["project_id"])
    assert data2["project_id"] == data["project_id"]
    v = data2["versievergelijking"]
    assert v["vorige"] == data["model_id"]
    assert [(e["global_id"], e["had_handmatige_koppelingen"]) for e in v["verdwenen"]] == [(ids["betonkolom"], True)]
    assert [e["naam"] for e in v["nieuw"]] == ["Nieuwe wand"]
    k = _koppelingen(client, data2["model_id"])
    assert k["status"][kzs] == "handmatig"
    assert {x["calculatieregel_id"] for x in k["koppelingen"] if x["global_id"] == kzs} == {"22.03", "22.25"}
    assert k["status"][nieuw.GlobalId] == "niet gekoppeld"
    assert ids["betonkolom"] not in k["status"]
    projecten = client.get("/api/projecten").json()
    assert len(projecten) == 1 and len(projecten[0]["versies"]) == 2
    assert client.get(f"/api/modellen/{data2['model_id']}/versievergelijking").json() == v


def test_upload_fase1_blijft_te_openen(tmp_path, monkeypatch, root, verwacht):
    """Een losse upload uit fase 1 (projecten/<model_id>/ met model.json) wordt een project met één versie."""
    map_ = tmp_path / "projecten"
    oud = map_ / "abc123def456"
    oud.mkdir(parents=True)
    bron = root / verwacht["testmodel"]["bestanden"]["IFC4"]
    (oud / bron.name).write_bytes(bron.read_bytes())
    (oud / "model.json").write_text(json.dumps({"model_id": "abc123def456", "bestandsnaam": bron.name,
                                                "geupload_op": "2026-12-04T10:00:00"}), encoding="utf-8")
    client = _app(map_, monkeypatch)
    projecten = client.get("/api/projecten").json()
    assert [[v["model_id"] for v in p["versies"]] for p in projecten] == [["abc123def456"]]
    assert set(_koppelingen(client, "abc123def456")["status"].values()) == {"automatisch"}
    assert client.get("/api/modellen/abc123def456/elementen").status_code == 200


def test_onbekend_project_bij_upload(omgeving, root, verwacht):
    client, *_ = omgeving
    pad = root / verwacht["testmodel"]["bestanden"]["IFC4"]
    r = client.post(f"/api/modellen?bestandsnaam={pad.name}&project_id=bestaatniet", content=pad.read_bytes(),
                    headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 404
