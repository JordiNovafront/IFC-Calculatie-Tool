"""De vaste basis voor het koppelen: calculatieregels uit de uittrekstaat en de koppeltabel van Bastiaan.

Beide worden één keer gelezen en opnieuw gelezen zodra een van de bestanden verandert (Bastiaan kan de
koppeltabel aanvullen terwijl de tool draait). Paden komen uit config/excel_mapping.yaml.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from backend.app.datamodel import Calculatieregel
from backend.app.excel.calculatieregels import laad_mapping, lees_calculatieregels
from backend.app.koppelen import KoppelRegel, lees_koppeltabel

ROOT = Path(__file__).resolve().parents[2]
MAPPING = ROOT / "config" / "excel_mapping.yaml"


@dataclass
class Basis:
    regels: list[Calculatieregel]
    tabel: list[KoppelRegel]
    meldingen: list[str] = field(default_factory=list)

    def regel(self, regel_id: str) -> Optional[Calculatieregel]:
        return next((r for r in self.regels if r.id == regel_id), None)


class Koppelbasis:
    def __init__(self, mapping: Path = MAPPING, template: Optional[Path] = None, koppeltabel: Optional[Path] = None):
        m = laad_mapping(mapping)
        self.mapping = mapping
        self.template = template or ROOT / m["standaard_template"]
        self.koppeltabel = koppeltabel or ROOT / m["koppeltabel"]["bestand"]
        self._stempel: Optional[tuple] = None
        self._basis: Optional[Basis] = None
        self._slot = threading.Lock()

    def huidig(self) -> Basis:
        stempel = tuple(p.stat().st_mtime_ns if p.exists() else None
                        for p in (self.mapping, self.template, self.koppeltabel))
        with self._slot:
            if self._basis is None or stempel != self._stempel:
                regels = lees_calculatieregels(self.mapping, self.template)
                if self.koppeltabel.exists():
                    tabel, meldingen = lees_koppeltabel(self.mapping, self.koppeltabel, regels)
                else:
                    tabel, meldingen = [], [f"Koppeltabel {self.koppeltabel.name} niet gevonden: niets automatisch gekoppeld."]
                self._basis, self._stempel = Basis(regels, tabel, meldingen), stempel
            return self._basis
