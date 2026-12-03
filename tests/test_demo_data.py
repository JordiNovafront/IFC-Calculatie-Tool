"""Fase 1, stap 1g: de online demo (GitHub Pages) gebruikt vooraf berekende waarden van het testmodel.

GitHub Pages kan geen Python draaien. tools/maak_demo_data.py rekent het testmodel door met dezelfde
backend en schrijft frontend/demo-data/testmodel.json. Deze test bewaakt dat dat bestand actueel is
en dat er alleen testmodelgegevens in staan (de repo is openbaar).
"""
import json

import pytest

from tools.maak_demo_data import DEMO_BESTAND, maak_demo_data


@pytest.fixture(scope="module")
def opgeslagen(root):
    pad = root / DEMO_BESTAND
    assert pad.is_file(), "Demodata ontbreekt: draai .venv/bin/python tools/maak_demo_data.py"
    return json.loads(pad.read_text(encoding="utf-8"))


def test_demodata_is_actueel(opgeslagen):
    assert opgeslagen == maak_demo_data(), "Demodata verouderd: draai .venv/bin/python tools/maak_demo_data.py"


def test_alleen_het_testmodel(opgeslagen, verwacht):
    assert opgeslagen["upload"]["bestandsnaam"] == "testmodel_ifc4.ifc"
    gids = {e["global_id"] for e in verwacht["testmodel"]["elementen"].values()}
    assert {e["global_id"] for e in opgeslagen["elementen"]} == gids
    assert set(opgeslagen["details"]) == gids
    tekst = json.dumps(opgeslagen)
    assert "/home/" not in tekst and "\\\\" not in tekst and ":/" not in tekst  # geen lokale paden


def test_wand_in_demodata(opgeslagen, verwacht):
    wand = verwacht["testmodel"]["elementen"]["betonwand"]
    w = opgeslagen["details"][wand["global_id"]]["maten"]["waarden"]
    assert (w["volume_bruto"], w["volume_netto"]) == pytest.approx((9.0, 8.55), rel=0.01)
