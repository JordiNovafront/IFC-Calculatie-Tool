"""Opslag van geüploade modellen in de projectenmap (lokaal, niet in git).

Per model een eigen map: projecten/<model_id>/ met een kopie van het IFC-bestand en model.json.
Het originele bestand van de gebruiker wordt nooit aangeraakt. SQLite komt in fase 2.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import AsyncIterator, Optional

from backend.app.ifc.inlezen import IfcLeesFout, IfcModel, lees_ifc
from backend.app.ifc.maten import ElementMaten, meet_model

ROOT = Path(__file__).resolve().parents[2]


def projecten_map() -> Path:
    """Map met projecten: IFC_PROJECTEN_MAP of anders projecten/ in de tool."""
    return Path(os.environ.get("IFC_PROJECTEN_MAP") or ROOT / "projecten")


class Geladen:
    """Een model in het geheugen: het ingelezen IFC en de berekende maten."""

    def __init__(self, model_id: str, info: dict, model: IfcModel, maten: dict[str, ElementMaten]):
        self.model_id = model_id
        self.info = info
        self.model = model
        self.maten = maten


class Opslag:
    def __init__(self, map_: Optional[Path] = None):
        self.map = map_ or projecten_map()
        self._geladen: dict[str, Geladen] = {}
        self._slot = threading.Lock()

    def lijst(self) -> list[dict]:
        if not self.map.is_dir():
            return []
        uit = []
        for info in sorted(self.map.glob("*/model.json")):
            uit.append(json.loads(info.read_text(encoding="utf-8")))
        return sorted(uit, key=lambda i: i["geupload_op"])

    async def bewaar_upload(self, bestandsnaam: str, stukken: AsyncIterator[bytes]) -> Geladen:
        """Schrijf de upload als kopie weg, lees en meet het model. Mislukt het, dan blijft er niets achter."""
        naam = Path(bestandsnaam).name
        if not naam.lower().endswith(".ifc"):
            raise IfcLeesFout(f"'{naam}' is geen .ifc-bestand. Kies een IFC-bestand (.ifc).")
        model_id = uuid.uuid4().hex[:12]
        doel = self.map / model_id
        doel.mkdir(parents=True)
        try:
            with open(doel / naam, "wb") as uit:
                async for stuk in stukken:
                    uit.write(stuk)
            info = {"model_id": model_id, "bestandsnaam": naam,
                    "geupload_op": datetime.now().isoformat(timespec="seconds")}
            geladen = self._lees(model_id, info)
            (doel / "model.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            return geladen
        except Exception:
            shutil.rmtree(doel, ignore_errors=True)
            raise

    def _lees(self, model_id: str, info: dict) -> Geladen:
        model = lees_ifc(self.map / model_id / info["bestandsnaam"])
        geladen = Geladen(model_id, info, model, meet_model(model))
        with self._slot:
            self._geladen[model_id] = geladen
        return geladen

    def haal(self, model_id: str) -> Optional[Geladen]:
        """Model uit het geheugen, of opnieuw inlezen uit de projectenmap (bijv. na een herstart)."""
        if model_id in self._geladen:
            return self._geladen[model_id]
        if not model_id.isalnum():
            return None
        info_pad = self.map / model_id / "model.json"
        if not info_pad.is_file():
            return None
        return self._lees(model_id, json.loads(info_pad.read_text(encoding="utf-8")))

    def ifc_pad(self, geladen: Geladen) -> Path:
        return self.map / geladen.model_id / geladen.info["bestandsnaam"]
