"""Vooraf berekende waarden van het testmodel voor de online demo (GitHub Pages, stap 1g).

GitHub Pages kan geen Python draaien. Dit script uploadt het testmodel naar de echte backend (in een
tijdelijke map) en bewaart alle antwoorden die de webpagina nodig heeft in frontend/demo-data/.
Alleen het testmodel: echte projecten komen nooit online.

    .venv/bin/python tools/maak_demo_data.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TESTMODEL = Path("tests/testmodel/testmodel_ifc4.ifc")
DEMO_BESTAND = Path("frontend/demo-data/testmodel.json")


def _afgerond(w, decimalen: int = 9):
    """Afronden, zodat kleine rekenverschillen tussen computers de vergelijking niet laten mislukken."""
    if isinstance(w, float):
        return round(w, decimalen) + 0.0
    if isinstance(w, dict):
        return {k: _afgerond(v, decimalen) for k, v in w.items()}
    if isinstance(w, list):
        return [_afgerond(v, decimalen) for v in w]
    return w


def maak_demo_data() -> dict:
    """Alle API-antwoorden voor het testmodel: upload, elementen, details, koppelingen (ter inzage), regels."""
    from fastapi.testclient import TestClient

    from backend.app.main import maak_app

    with tempfile.TemporaryDirectory() as tmp:
        oud = os.environ.get("IFC_PROJECTEN_MAP")
        os.environ["IFC_PROJECTEN_MAP"] = tmp
        try:
            client = TestClient(maak_app())
            upload = client.post(f"/api/modellen?bestandsnaam={TESTMODEL.name}",
                                 content=(ROOT / TESTMODEL).read_bytes(),
                                 headers={"Content-Type": "application/octet-stream"}).json()
            mid = upload["model_id"]
            elementen = client.get(f"/api/modellen/{mid}/elementen").json()
            details = {e["global_id"]: client.get(f"/api/modellen/{mid}/elementen/{e['global_id']}").json()
                       for e in elementen}
            koppelingen = client.get(f"/api/modellen/{mid}/koppelingen").json()
            calculatieregels = client.get("/api/calculatieregels").json()
        finally:
            if oud is None:
                os.environ.pop("IFC_PROJECTEN_MAP", None)
            else:
                os.environ["IFC_PROJECTEN_MAP"] = oud
    upload["model_id"] = upload["project_id"] = "demo"
    return _afgerond({"upload": upload, "elementen": elementen, "details": details, "koppelingen": koppelingen,
                      "calculatieregels": calculatieregels})


def main() -> None:
    doel = ROOT / DEMO_BESTAND
    doel.parent.mkdir(parents=True, exist_ok=True)
    doel.write_text(json.dumps(maak_demo_data(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Geschreven: {doel.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
