"""Fase 2c: opslag per project in één SQLite-bestand (modelversies, handmatige koppelingen)."""
import sqlite3

from backend.app.datamodel import Element, Koppelbron, Koppeling
from backend.app.projectdb import ProjectDatabase


def _k(gid, regel, kolom=None, meetwijze="volume_netto"):
    return Koppeling(global_id=gid, calculatieregel_id=regel, hoeveelheidskolom=kolom, meetwijze=meetwijze,
                     bron=Koppelbron.handmatig)


def test_modelversies_en_elementen(tmp_path):
    db = ProjectDatabase(tmp_path / "project.sqlite")
    db.voeg_versie("v1", "model.ifc", "v1/model.ifc", "abc", [Element(global_id="a", ifc_klasse="IfcWall", naam="A")])
    db.voeg_versie("v2", "model.ifc", "v2/model.ifc", "def", [Element(global_id="b", ifc_klasse="IfcSlab")])
    assert [v["model_id"] for v in db.versies()] == ["v1", "v2"]
    assert db.versie("v1")["sha256"] == "abc"
    assert [(e["global_id"], e["naam"]) for e in db.elementen_van_versie("v1")] == [("a", "A")]


def test_handmatige_koppelingen_blijven_bewaard(tmp_path):
    pad = tmp_path / "project.sqlite"
    db = ProjectDatabase(pad)
    db.zet_handmatig("a", [_k("a", "21.05"), _k("a", "21.05", "J", "wapening_via_kengetal")])
    db.zet_handmatig("b", [])  # bewust niets gekoppeld
    db = ProjectDatabase(pad)  # "herstart"
    hand = db.handmatig()
    assert set(hand) == {"a", "b"}
    assert [(k.calculatieregel_id, k.hoeveelheidskolom) for k in hand["a"]] == [("21.05", None), ("21.05", "J")]
    assert all(k.bron == Koppelbron.handmatig for k in hand["a"])
    assert hand["b"] == []


def test_zet_handmatig_vervangt_en_wis_maakt_weer_automatisch(tmp_path):
    db = ProjectDatabase(tmp_path / "project.sqlite")
    db.zet_handmatig("a", [_k("a", "21.05"), _k("a", "21.08")])
    db.zet_handmatig("a", [_k("a", "22.03", meetwijze="zijvlak_bruto_per_zijde")])
    assert [k.calculatieregel_id for k in db.handmatig()["a"]] == ["22.03"]
    db.wis_handmatig(["a"])
    assert db.handmatig() == {}


def test_bestand_is_gewoon_sqlite(tmp_path):
    pad = tmp_path / "project.sqlite"
    ProjectDatabase(pad).zet_handmatig("a", [_k("a", "21.05")])
    tabellen = {r[0] for r in sqlite3.connect(pad).execute("select name from sqlite_master where type='table'")}
    assert {"modelversies", "versie_elementen", "handmatig", "koppelingen"} <= tabellen
