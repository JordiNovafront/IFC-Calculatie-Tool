"""De webserver van de hoeveelhedentool (lokaal).

Starten:  start.bat (Windows) of ./start.sh, of: .venv/bin/python -m backend.app.main [--open]
          en open http://localhost:8000 (met --open gaat de browser vanzelf open)

De server levert de API (/api/...) en, als die gebouwd is, de webpagina uit frontend/dist.
Alles draait op de eigen computer; er gaat niets naar internet.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ifcopenshell.util.element as ue

from backend.app.datamodel import Koppeling
from backend.app.ifc.inlezen import IfcLeesFout
from backend.app.ifc.maten import som_3d_blok
from backend.app.koppelen import MEETWIJZEN
from backend.app.projecten import Geladen, Opslag, ProjectNietGevonden

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "dist"


class Selectie(BaseModel):
    global_ids: list[str]


class NieuwProject(BaseModel):
    naam: str


class KoppelingWijziging(BaseModel):
    global_ids: list[str]
    calculatieregel_id: Optional[str] = None
    hoeveelheidskolom: Optional[str] = None  # kolomletter; None = hoofdhoeveelheid
    meetwijze: Optional[str] = None


def _waarde(w):
    if isinstance(w, (str, int, float, bool)) or w is None:
        return w
    if isinstance(w, (list, tuple)):
        return [_waarde(x) for x in w]
    return str(w)


def eigenschappen(el) -> dict[str, dict]:
    """Alle property sets en base quantities van een element, als {set: {eigenschap: waarde}}."""
    uit = {}
    for naam, props in ue.get_psets(el).items():
        uit[naam] = {k: _waarde(v) for k, v in props.items() if k != "id"}
    return dict(sorted(uit.items()))


def maak_app() -> FastAPI:
    app = FastAPI(title="IFC-hoeveelhedentool BMN De Klerk")
    opslag = Opslag()

    def model_of_404(model_id: str) -> Geladen:
        geladen = opslag.haal(model_id)
        if geladen is None:
            raise HTTPException(404, f"Model '{model_id}' niet gevonden.")
        return geladen

    @app.get("/api/modellen")
    def modellen():
        return opslag.lijst()

    @app.get("/api/projecten")
    def projecten():
        return opslag.projecten()

    @app.post("/api/projecten")
    def nieuw_project(project: NieuwProject):
        return opslag.maak_project(project.naam)

    @app.post("/api/modellen")
    async def upload(request: Request, bestandsnaam: str, project_id: Optional[str] = None):
        try:
            geladen = await opslag.bewaar_upload(bestandsnaam, request.stream(), project_id)
        except IfcLeesFout as fout:
            raise HTTPException(400, str(fout))
        except ProjectNietGevonden as fout:
            raise HTTPException(404, str(fout))
        return {"model_id": geladen.model_id, "project_id": geladen.project_id,
                "bestandsnaam": geladen.info["bestandsnaam"], "rapport": geladen.model.rapport.model_dump(),
                "versievergelijking": opslag.versievergelijking(geladen)}

    @app.get("/api/modellen/{model_id}/versievergelijking")
    def versievergelijking(model_id: str):
        return opslag.versievergelijking(model_of_404(model_id))

    @app.get("/api/calculatieregels")
    def calculatieregels():
        basis = opslag.koppelbasis.huidig()
        return {"regels": [{"id": r.id, "hoofdstuk": r.hoofdstuk, "titel": r.titel,
                            "hoeveelheden": [{"naam": h.naam, "kolom": h.kolom, "eenheid": h.eenheid}
                                             for h in r.hoeveelheden]} for r in basis.regels],
                "meetwijzen": [{"naam": m.naam, "eenheid": m.eenheid, "omschrijving": m.omschrijving}
                               for m in MEETWIJZEN.values()]}

    def _elementen_of_400(g: Geladen, global_ids: list[str]) -> list[str]:
        onbekend = [i for i in global_ids if i not in g.maten or g.model.element(i).onderdeel_van]
        if onbekend or not global_ids:
            raise HTTPException(400, f"Onbekende elementen: {', '.join(onbekend) or '(geen gekozen)'}")
        return global_ids

    @app.get("/api/modellen/{model_id}/koppelingen")
    def koppelingen(model_id: str):
        return opslag.koppelingen(model_of_404(model_id))

    @app.post("/api/modellen/{model_id}/koppelingen/toevoegen")
    def koppeling_toevoegen(model_id: str, w: KoppelingWijziging):
        g = model_of_404(model_id)
        ids = _elementen_of_400(g, w.global_ids)
        regel = opslag.koppelbasis.huidig().regel(w.calculatieregel_id or "")
        if regel is None:
            raise HTTPException(400, f"Calculatieregel '{w.calculatieregel_id}' bestaat niet.")
        kolom = regel.hoeveelheidskolom(w.hoeveelheidskolom)
        if kolom is None:
            raise HTTPException(400, f"Calculatieregel {regel.id} heeft geen hoeveelheidskolom {w.hoeveelheidskolom}.")
        meetwijze = MEETWIJZEN.get(w.meetwijze or "")
        if meetwijze is None:
            raise HTTPException(400, f"Onbekende meetwijze '{w.meetwijze}'.")
        if kolom.eenheid and meetwijze.eenheid != kolom.eenheid:
            raise HTTPException(400, f"Meetwijze '{meetwijze.naam}' geeft {meetwijze.eenheid}, maar '{kolom.naam}' "
                                     f"van {regel.id} is in {kolom.eenheid}.")
        hoofd = kolom is regel.hoeveelheden[0]
        opslag.wijzig_koppelingen(g, ids, toevoegen=Koppeling(
            global_id=ids[0], calculatieregel_id=regel.id, hoeveelheidskolom=None if hoofd else kolom.kolom,
            meetwijze=meetwijze.naam))
        return opslag.koppelingen(g)

    @app.post("/api/modellen/{model_id}/koppelingen/verwijderen")
    def koppeling_verwijderen(model_id: str, w: KoppelingWijziging):
        g = model_of_404(model_id)
        opslag.wijzig_koppelingen(g, _elementen_of_400(g, w.global_ids),
                                  verwijderen=(w.calculatieregel_id or "", w.hoeveelheidskolom))
        return opslag.koppelingen(g)

    @app.post("/api/modellen/{model_id}/koppelingen/automatisch")
    def koppeling_automatisch(model_id: str, w: KoppelingWijziging):
        g = model_of_404(model_id)
        opslag.terug_naar_automatisch(g, _elementen_of_400(g, w.global_ids))
        return opslag.koppelingen(g)

    @app.get("/api/modellen/{model_id}/rapport")
    def rapport(model_id: str):
        return model_of_404(model_id).model.rapport.model_dump()

    @app.get("/api/modellen/{model_id}/elementen")
    def elementen(model_id: str):
        g = model_of_404(model_id)
        return [{**e.model_dump(), "soort": g.maten[e.global_id].soort} for e in g.model.elementen]

    @app.get("/api/modellen/{model_id}/maten")
    def alle_maten(model_id: str):
        return {gid: m.model_dump() for gid, m in model_of_404(model_id).maten.items()}

    @app.get("/api/modellen/{model_id}/elementen/{global_id}")
    def element(model_id: str, global_id: str):
        g = model_of_404(model_id)
        if global_id not in g.maten:
            raise HTTPException(404, f"Element '{global_id}' niet gevonden in dit model.")
        return {"element": g.model.element(global_id).model_dump(),
                "maten": g.maten[global_id].model_dump(),
                "eigenschappen": eigenschappen(g.model.ifc_element(global_id))}

    @app.post("/api/modellen/{model_id}/3d-blok")
    def blok(model_id: str, selectie: Selectie):
        g = model_of_404(model_id)
        gekozen = [g.maten[i] for i in selectie.global_ids if i in g.maten]
        return {**som_3d_blok(gekozen), "aantal": len(gekozen)}

    @app.get("/api/modellen/{model_id}/ifc")
    def ifc_bestand(model_id: str):
        g = model_of_404(model_id)
        return FileResponse(opslag.ifc_pad(g), media_type="application/octet-stream",
                            filename=g.info["bestandsnaam"])

    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


def main() -> None:
    import sys
    import threading
    import webbrowser

    import uvicorn

    poort = int(os.environ.get("POORT", "8000"))
    adres = f"http://localhost:{poort}"
    if not FRONTEND.is_dir():
        print("Let op: de webpagina is nog niet gebouwd (cd frontend && npm ci && npm run build). Alleen de API draait.")
    print(f"IFC-hoeveelhedentool draait op {adres}  (stoppen: Ctrl+C)")
    if "--open" in sys.argv[1:]:
        threading.Timer(1.5, webbrowser.open, args=[adres]).start()
    uvicorn.run(maak_app(), host="127.0.0.1", port=poort, log_level="warning")


if __name__ == "__main__":
    main()
