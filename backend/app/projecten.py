"""Projecten en modelversies in de projectenmap (lokaal, niet in git).

Opbouw (fase 2):

    projecten/<project_id>/project.json          naam van het project
    projecten/<project_id>/project.sqlite        modelversies en handmatige koppelingen (zie projectdb.py)
    projecten/<project_id>/<model_id>/<bestand>.ifc + model.json   één modelversie (kopie van de upload)

Een losse upload uit fase 1 (projecten/<model_id>/ met model.json) wordt bij het opstarten een project met
één versie; de bestanden blijven waar ze staan. Het originele bestand van de gebruiker wordt nooit aangeraakt.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import AsyncIterator, Optional

from backend.app.datamodel import Koppelbron, Koppeling
from backend.app.ifc.inlezen import IfcLeesFout, IfcModel, lees_ifc
from backend.app.ifc.maten import ElementMaten, meet_model
from backend.app.koppelbasis import Koppelbasis
from backend.app.koppelen import koppelstatus, stel_koppelingen_voor
from backend.app.projectdb import ProjectDatabase

ROOT = Path(__file__).resolve().parents[2]


def projecten_map() -> Path:
    """Map met projecten: IFC_PROJECTEN_MAP of anders projecten/ in de tool."""
    return Path(os.environ.get("IFC_PROJECTEN_MAP") or ROOT / "projecten")


class ProjectNietGevonden(Exception):
    pass


class Geladen:
    """Een modelversie in het geheugen: het ingelezen IFC, de berekende maten en het project."""

    def __init__(self, model_id: str, info: dict, model: IfcModel, maten: dict[str, ElementMaten],
                 project_id: str, ifc_pad: Path):
        self.model_id = model_id
        self.info = info
        self.model = model
        self.maten = maten
        self.project_id = project_id
        self.ifc_pad = ifc_pad


def _sha256(pad: Path) -> str:
    h = hashlib.sha256()
    with open(pad, "rb") as f:
        for stuk in iter(lambda: f.read(1 << 20), b""):
            h.update(stuk)
    return h.hexdigest()


class Opslag:
    def __init__(self, map_: Optional[Path] = None, koppelbasis: Optional[Koppelbasis] = None):
        self.map = map_ or projecten_map()
        self.koppelbasis = koppelbasis or Koppelbasis()
        self._geladen: dict[str, Geladen] = {}
        self._slot = threading.Lock()
        self._model_project: dict[str, str] = {}
        self._zet_fase1_uploads_om()
        for p in self._project_ids():
            for v in self.db(p).versies():
                self._model_project[v["model_id"]] = p

    # --- projecten ---
    def _project_ids(self) -> list[str]:
        if not self.map.is_dir():
            return []
        return sorted(p.parent.name for p in self.map.glob("*/project.json"))

    def db(self, project_id: str) -> ProjectDatabase:
        return ProjectDatabase(self.map / project_id / "project.sqlite")

    def project(self, project_id: str) -> dict:
        pad = self.map / project_id / "project.json"
        if not re.fullmatch(r"[A-Za-z0-9_-]+", project_id) or not pad.is_file():
            raise ProjectNietGevonden(f"Project '{project_id}' niet gevonden.")
        return json.loads(pad.read_text(encoding="utf-8"))

    def maak_project(self, naam: str, project_id: Optional[str] = None) -> dict:
        naam = naam.strip() or "Project"
        project_id = project_id or uuid.uuid4().hex[:12]
        (self.map / project_id).mkdir(parents=True, exist_ok=True)
        info = {"project_id": project_id, "naam": naam, "aangemaakt_op": datetime.now().isoformat(timespec="seconds")}
        (self.map / project_id / "project.json").write_text(json.dumps(info, ensure_ascii=False, indent=2),
                                                           encoding="utf-8")
        self.db(project_id)
        return info

    def projecten(self) -> list[dict]:
        uit = []
        for p in self._project_ids():
            info = self.project(p)
            uit.append({**info, "versies": [{k: v[k] for k in ("model_id", "bestandsnaam", "geupload_op")}
                                            for v in self.db(p).versies()]})
        return sorted(uit, key=lambda i: i["aangemaakt_op"])

    def _zet_fase1_uploads_om(self) -> None:
        """Losse uploads uit fase 1 worden een project met één versie (bestanden blijven staan)."""
        if not self.map.is_dir():
            return
        for info_pad in self.map.glob("*/model.json"):
            map_ = info_pad.parent
            if (map_ / "project.json").exists():
                continue
            info = json.loads(info_pad.read_text(encoding="utf-8"))
            ifc = map_ / info["bestandsnaam"]
            if not ifc.is_file():
                continue
            self.maak_project(Path(info["bestandsnaam"]).stem, project_id=map_.name)
            self.db(map_.name).voeg_versie(info["model_id"], info["bestandsnaam"], info["bestandsnaam"],
                                           _sha256(ifc), [], geupload_op=info.get("geupload_op"))

    # --- modelversies ---
    def lijst(self) -> list[dict]:
        uit = []
        for p in self.projecten():
            uit += [{**v, "project_id": p["project_id"]} for v in p["versies"]]
        return sorted(uit, key=lambda i: i["geupload_op"])

    async def bewaar_upload(self, bestandsnaam: str, stukken: AsyncIterator[bytes],
                            project_id: Optional[str] = None) -> Geladen:
        """Schrijf de upload als kopie weg, lees en meet het model. Mislukt het, dan blijft er niets achter.

        Zonder project_id wordt een nieuw project gemaakt met de bestandsnaam als naam.
        """
        naam = Path(bestandsnaam).name
        if not naam.lower().endswith(".ifc"):
            raise IfcLeesFout(f"'{naam}' is geen .ifc-bestand. Kies een IFC-bestand (.ifc).")
        nieuw_project = project_id is None
        if project_id is not None:
            self.project(project_id)  # bestaat het?
        else:
            project_id = self.maak_project(Path(naam).stem)["project_id"]
        model_id = uuid.uuid4().hex[:12]
        doel = self.map / project_id / model_id
        doel.mkdir(parents=True)
        try:
            with open(doel / naam, "wb") as uit:
                async for stuk in stukken:
                    uit.write(stuk)
            info = {"model_id": model_id, "bestandsnaam": naam, "project_id": project_id,
                    "geupload_op": datetime.now().isoformat(timespec="seconds")}
            geladen = self._lees(model_id, info, project_id, doel / naam)
            self.db(project_id).voeg_versie(model_id, naam, f"{model_id}/{naam}", _sha256(doel / naam),
                                            geladen.model.elementen, geupload_op=info["geupload_op"])
            (doel / "model.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            self._model_project[model_id] = project_id
            return geladen
        except Exception:
            shutil.rmtree(self.map / project_id if nieuw_project else doel, ignore_errors=True)
            with self._slot:
                self._geladen.pop(model_id, None)
            raise

    def _lees(self, model_id: str, info: dict, project_id: str, ifc_pad: Path) -> Geladen:
        model = lees_ifc(ifc_pad)
        geladen = Geladen(model_id, info, model, meet_model(model), project_id, ifc_pad)
        with self._slot:
            self._geladen[model_id] = geladen
        return geladen

    def haal(self, model_id: str) -> Optional[Geladen]:
        """Modelversie uit het geheugen, of opnieuw inlezen uit de projectenmap (bijv. na een herstart)."""
        if model_id in self._geladen:
            return self._geladen[model_id]
        project_id = self._model_project.get(model_id)
        if project_id is None:
            return None
        db = self.db(project_id)
        versie = db.versie(model_id)
        geladen = self._lees(model_id, {k: versie[k] for k in ("model_id", "bestandsnaam", "geupload_op")}
                             | {"project_id": project_id}, project_id, self.map / project_id / versie["pad"])
        if not db.elementen_van_versie(model_id):
            db.vul_elementen(model_id, geladen.model.elementen)
        return geladen

    def ifc_pad(self, geladen: Geladen) -> Path:
        return geladen.ifc_pad

    def versievergelijking(self, geladen: Geladen) -> dict:
        """Vergelijk deze modelversie met de vorige van het project (op GlobalId)."""
        db = self.db(geladen.project_id)
        ids = [v["model_id"] for v in db.versies()]
        plek = ids.index(geladen.model_id)
        if plek == 0:
            return {"vorige": None, "verdwenen": [], "nieuw": []}
        vorige = ids[plek - 1]
        oud = {e["global_id"]: e for e in db.elementen_van_versie(vorige)}
        nu = {e.global_id: e for e in geladen.model.elementen if not e.onderdeel_van}
        handmatig = db.handmatig()
        return {
            "vorige": vorige,
            "verdwenen": [{**oud[g], "had_handmatige_koppelingen": g in handmatig} for g in sorted(set(oud) - set(nu))],
            "nieuw": [{"global_id": g, "ifc_klasse": nu[g].ifc_klasse, "naam": nu[g].naam}
                      for g in sorted(set(nu) - set(oud))] if oud else [],
        }

    # --- koppelingen ---
    def koppelingen(self, geladen: Geladen) -> dict:
        """Koppelingen van een modelversie: handmatig waar de calculator gekozen heeft, verder automatisch."""
        basis = self.koppelbasis.huidig()
        handmatig = self.db(geladen.project_id).handmatig()
        aanwezig = {e.global_id for e in geladen.model.elementen}
        auto = stel_koppelingen_voor(geladen.model.elementen, basis.tabel)
        lijst = [k for k in auto if k.global_id not in handmatig]
        lijst += [k for g, ks in handmatig.items() if g in aanwezig for k in ks]
        hand_hier = {g for g in handmatig if g in aanwezig}
        return {"status": koppelstatus(geladen.model.elementen, lijst, hand_hier),
                "handmatig": sorted(hand_hier),
                "koppelingen": [k.model_dump(mode="json") for k in lijst], "meldingen": basis.meldingen}

    def _huidige_van(self, geladen: Geladen, global_id: str) -> list[Koppeling]:
        handmatig = self.db(geladen.project_id).handmatig()
        if global_id in handmatig:
            return handmatig[global_id]
        auto = stel_koppelingen_voor([geladen.model.element(global_id)], self.koppelbasis.huidig().tabel)
        return [k.model_copy(update={"bron": Koppelbron.handmatig}) for k in auto]

    def wijzig_koppelingen(self, geladen: Geladen, global_ids: list[str], toevoegen: Optional[Koppeling] = None,
                           verwijderen: Optional[tuple[str, Optional[str]]] = None) -> None:
        """Handmatig koppelen: de koppelingen van deze elementen worden handmatig (handmatig wint altijd)."""
        db = self.db(geladen.project_id)
        for g in global_ids:
            huidig = self._huidige_van(geladen, g)
            if verwijderen is not None:
                huidig = [k for k in huidig if (k.calculatieregel_id, k.hoeveelheidskolom) != verwijderen]
            if toevoegen is not None:
                nieuw = toevoegen.model_copy(update={"global_id": g, "bron": Koppelbron.handmatig})
                huidig = [k for k in huidig if k.sleutel != nieuw.sleutel] + [nieuw]
            db.zet_handmatig(g, huidig)

    def terug_naar_automatisch(self, geladen: Geladen, global_ids: list[str]) -> None:
        self.db(geladen.project_id).wis_handmatig(global_ids)
