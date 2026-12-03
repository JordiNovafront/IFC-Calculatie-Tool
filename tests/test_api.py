"""Fase 1, stap 1c: de API die de browser gebruikt.

Een IFC-bestand wordt geüpload als kopie in de projectenmap; het origineel blijft onaangeroerd.
"""
import hashlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("IFC_PROJECTEN_MAP", str(tmp_path / "projecten"))
    from backend.app.main import maak_app

    return TestClient(maak_app())


def _upload(client, pad):
    with open(pad, "rb") as f:
        return client.post(f"/api/modellen?bestandsnaam={pad.name}", content=f.read(),
                           headers={"Content-Type": "application/octet-stream"})


@pytest.fixture()
def geladen(client, root, verwacht):
    pad = root / verwacht["testmodel"]["bestanden"]["IFC4"]
    antwoord = _upload(client, pad)
    assert antwoord.status_code == 200, antwoord.text
    return client, antwoord.json()


def test_upload_geeft_importrapport(geladen):
    _, data = geladen
    assert data["model_id"]
    assert data["rapport"]["aantal_elementen"] == 5
    assert data["rapport"]["per_klasse"]["IfcWall"] == 2


def test_betonwand_9_00_bruto_8_55_netto(geladen, verwacht):
    client, data = geladen
    wand = verwacht["testmodel"]["elementen"]["betonwand"]
    r = client.get(f"/api/modellen/{data['model_id']}/elementen/{wand['global_id']}")
    assert r.status_code == 200, r.text
    el = r.json()
    assert el["element"]["naam"] == "Betonwand"
    assert el["maten"]["waarden"]["volume_bruto"] == pytest.approx(9.0, rel=0.01)
    assert el["maten"]["waarden"]["volume_netto"] == pytest.approx(8.55, rel=0.01)
    assert len(el["maten"]["sparingen"]) == 1
    # alle property sets, ook de base quantities
    assert "Qto_WallBaseQuantities" in el["eigenschappen"]


def test_elementenlijst_voor_de_modelboom(geladen):
    client, data = geladen
    lijst = client.get(f"/api/modellen/{data['model_id']}/elementen").json()
    assert len(lijst) == 5
    assert {e["verdieping"] for e in lijst} == {"00 Begane grond"}
    assert {e["soort"] for e in lijst} == {"wand", "vloer", "kolom", "kozijn"}


def test_3d_blok(geladen, verwacht):
    client, data = geladen
    el = verwacht["testmodel"]["elementen"]
    ids = [el[s]["global_id"] for s in ("betonwand", "betonvloer", "betonkolom")]
    r = client.post(f"/api/modellen/{data['model_id']}/3d-blok", json={"global_ids": ids}).json()
    assert r["bruto"] == pytest.approx(29.48, rel=0.01)
    assert r["netto"] == pytest.approx(29.03, rel=0.01)
    assert r["aantal"] == 3


def test_ifc_bestand_voor_de_viewer(geladen, root, verwacht):
    client, data = geladen
    r = client.get(f"/api/modellen/{data['model_id']}/ifc")
    assert r.status_code == 200
    assert r.content == (root / verwacht["testmodel"]["bestanden"]["IFC4"]).read_bytes()


def test_origineel_onaangeroerd_en_kopie_in_projectenmap(client, root, verwacht, tmp_path):
    pad = root / verwacht["testmodel"]["bestanden"]["IFC2X3"]
    voor = hashlib.sha256(pad.read_bytes()).hexdigest()
    data = _upload(client, pad).json()
    assert hashlib.sha256(pad.read_bytes()).hexdigest() == voor
    kopieen = list((tmp_path / "projecten").rglob("*.ifc"))
    assert len(kopieen) == 1 and data["model_id"] in str(kopieen[0])


def test_geen_ifc_geeft_nederlandse_fout(client):
    r = client.post("/api/modellen?bestandsnaam=tekst.ifc", content=b"Hallo",
                    headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 400
    assert "geen geldig IFC-bestand" in r.json()["detail"]
    # geen kapotte kopie achtergelaten
    assert client.get("/api/modellen").json() == []


def test_alleen_ifc_extensie(client):
    r = client.post("/api/modellen?bestandsnaam=plaatje.png", content=b"x",
                    headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 400
    assert ".ifc" in r.json()["detail"]


def test_onbekend_model_of_element(geladen):
    client, data = geladen
    assert client.get("/api/modellen/bestaatniet/rapport").status_code == 404
    r = client.get(f"/api/modellen/{data['model_id']}/elementen/bestaatniet")
    assert r.status_code == 404 and "niet gevonden" in r.json()["detail"]


def test_model_blijft_na_herstart_beschikbaar(geladen, monkeypatch):
    """Na een herstart van de server staat het model nog in de projectenmap en wordt het opnieuw gelezen."""
    client, data = geladen
    from backend.app.main import maak_app

    nieuw = TestClient(maak_app())
    r = nieuw.get(f"/api/modellen/{data['model_id']}/rapport")
    assert r.status_code == 200 and r.json()["aantal_elementen"] == 5
    assert [m["model_id"] for m in nieuw.get("/api/modellen").json()] == [data["model_id"]]
