"""Opslag van één project in één SQLite-bestand (projecten/<project>/project.sqlite, niet in git).

Wat er bewaard wordt:
- modelversies: elk geüpload IFC-bestand van het project (bestand, datum, SHA-256);
- versie_elementen: de elementen per versie (GlobalId, klasse, naam), om versies te vergelijken;
- handmatig + koppelingen: de elementen waarvan de calculator de koppelingen zelf heeft gekozen, met die
  koppelingen. Handmatig wint altijd van automatisch.

Automatische koppelingen worden niet bewaard: die volgen elke keer opnieuw uit de koppeltabel, zodat een
aangevulde koppeltabel meteen doorwerkt.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Iterable

from backend.app.datamodel import Element, Koppelbron, Koppeling

SCHEMA = """
create table if not exists modelversies (
    model_id text primary key, bestandsnaam text not null, pad text not null,
    geupload_op text not null, sha256 text not null);
create table if not exists versie_elementen (
    model_id text not null references modelversies(model_id), global_id text not null,
    ifc_klasse text not null, naam text, primary key (model_id, global_id));
create table if not exists handmatig (global_id text primary key, gewijzigd_op text not null);
create table if not exists koppelingen (
    global_id text not null references handmatig(global_id), calculatieregel_id text not null,
    hoeveelheidskolom text not null default '', meetwijze text not null, meegenomen integer not null default 1,
    reden_uitgesloten text, volgorde integer not null,
    primary key (global_id, calculatieregel_id, hoeveelheidskolom));
"""


class ProjectDatabase:
    def __init__(self, pad: Path):
        self.pad = Path(pad)
        self.pad.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._verbind()) as db, db:
            db.executescript(SCHEMA)

    def _verbind(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.pad)
        db.row_factory = sqlite3.Row
        return db

    # --- modelversies ---
    def voeg_versie(self, model_id: str, bestandsnaam: str, pad: str, sha256: str,
                    elementen: Iterable[Element], geupload_op: str | None = None) -> None:
        with closing(self._verbind()) as db, db:
            db.execute("insert into modelversies values (?, ?, ?, ?, ?)",
                       (model_id, bestandsnaam, pad, geupload_op or datetime.now().isoformat(timespec="seconds"),
                        sha256))
            db.executemany("insert into versie_elementen values (?, ?, ?, ?)",
                           [(model_id, e.global_id, e.ifc_klasse, e.naam) for e in elementen if not e.onderdeel_van])

    def vul_elementen(self, model_id: str, elementen: Iterable[Element]) -> None:
        """Elementen van een versie alsnog vastleggen (bij een omgezette upload uit fase 1)."""
        with closing(self._verbind()) as db, db:
            db.executemany("insert or ignore into versie_elementen values (?, ?, ?, ?)",
                           [(model_id, e.global_id, e.ifc_klasse, e.naam) for e in elementen if not e.onderdeel_van])

    def versies(self) -> list[dict]:
        with closing(self._verbind()) as db:
            return [dict(r) for r in db.execute("select * from modelversies order by geupload_op, rowid")]

    def versie(self, model_id: str) -> dict | None:
        with closing(self._verbind()) as db:
            r = db.execute("select * from modelversies where model_id = ?", (model_id,)).fetchone()
            return dict(r) if r else None

    def elementen_van_versie(self, model_id: str) -> list[dict]:
        with closing(self._verbind()) as db:
            return [dict(r) for r in db.execute(
                "select global_id, ifc_klasse, naam from versie_elementen where model_id = ? order by global_id",
                (model_id,))]

    # --- handmatige koppelingen ---
    def handmatig(self) -> dict[str, list[Koppeling]]:
        """Per handmatig element de gekozen koppelingen (een lege lijst = bewust niet gekoppeld)."""
        with closing(self._verbind()) as db:
            uit: dict[str, list[Koppeling]] = {r["global_id"]: [] for r in db.execute("select global_id from handmatig")}
            for r in db.execute("select * from koppelingen order by global_id, volgorde"):
                uit[r["global_id"]].append(Koppeling(
                    global_id=r["global_id"], calculatieregel_id=r["calculatieregel_id"],
                    hoeveelheidskolom=r["hoeveelheidskolom"] or None, meetwijze=r["meetwijze"],
                    meegenomen=bool(r["meegenomen"]), reden_uitgesloten=r["reden_uitgesloten"],
                    bron=Koppelbron.handmatig))
            return uit

    def zet_handmatig(self, global_id: str, koppelingen: list[Koppeling]) -> None:
        """Maak de koppelingen van dit element handmatig en vervang ze door deze lijst."""
        with closing(self._verbind()) as db, db:
            db.execute("delete from koppelingen where global_id = ?", (global_id,))
            db.execute("insert or replace into handmatig values (?, ?)",
                       (global_id, datetime.now().isoformat(timespec="seconds")))
            db.executemany("insert into koppelingen values (?, ?, ?, ?, ?, ?, ?)", [
                (global_id, k.calculatieregel_id, k.hoeveelheidskolom or "", k.meetwijze, int(k.meegenomen),
                 k.reden_uitgesloten, i) for i, k in enumerate(koppelingen)])

    def wis_handmatig(self, global_ids: Iterable[str]) -> None:
        """Terug naar automatisch: de handmatige koppelingen van deze elementen vervallen."""
        ids = list(global_ids)
        with closing(self._verbind()) as db, db:
            db.executemany("delete from koppelingen where global_id = ?", [(g,) for g in ids])
            db.executemany("delete from handmatig where global_id = ?", [(g,) for g in ids])
