"""Fase 2: elementen koppelen aan calculatieregels (STABU) via de koppeltabel.

De koppeltabel `config/stabu_koppeling.xlsx` beheert Bastiaan. Eén rij = één koppeling: als de
voorwaarden kloppen (IFC-klasse, en eventueel materiaal, typenaam, NL-SfB), dan hoort het element bij
die calculatieregel, met die hoeveelheid en die meetwijze. Een element krijgt de koppelingen van alle
rijen die erop passen (veel-op-veel: een betonwand krijgt beton, bekisting en wapening).

De opbouw van de koppeltabel (tabblad, kopregel, kolomnamen) staat in config/excel_mapping.yaml.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

import ifcopenshell
import openpyxl
from pydantic import BaseModel

from backend.app.datamodel import Calculatieregel, Element, Koppelbron, Koppeling
from backend.app.excel.calculatieregels import laad_mapping
from backend.app.ifc.maten import LABELS

ROOT = Path(__file__).resolve().parents[2]


# --- meetwijzen -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Meetwijze:
    """Hoe een hoeveelheid uit de maten van een element volgt (het rekenen zelf is fase 3).

    hoeveelheid = maat x factor (x kengetal, als er een kengetal genoemd is).
    """

    naam: str
    eenheid: str  # m1, m2, m3, st, kg
    omschrijving: str
    maat: str  # maat van het element (zie backend/app/ifc/maten.py)
    factor: float = 1.0
    kengetal: Optional[str] = None  # naam van het kengetal in de meetinstellingen (fase 4)


def _eenheid(e: str) -> str:
    return "m1" if e == "m" else e


MEETWIJZEN: dict[str, Meetwijze] = {
    naam: Meetwijze(naam, _eenheid(eenheid), label, naam) for naam, (label, eenheid) in LABELS.items()
}
MEETWIJZEN.update({
    "zijvlak_bruto_2_zijden": Meetwijze("zijvlak_bruto_2_zijden", "m2", "Zijvlak bruto, 2 zijden (bijv. bekisting)",
                                        "zijvlak_bruto_per_zijde", 2.0),
    "zijvlak_netto_2_zijden": Meetwijze("zijvlak_netto_2_zijden", "m2", "Zijvlak netto, 2 zijden",
                                        "zijvlak_netto_per_zijde", 2.0),
    "wapening_via_kengetal": Meetwijze("wapening_via_kengetal", "kg",
                                       "Wapening: volume netto x kengetal kg/m³ (kengetal in fase 4)",
                                       "volume_netto", 1.0, "wapening_kg_m3"),
})


# --- koppeltabel -----------------------------------------------------------------------------------

class KoppelRegel(BaseModel):
    """Eén rij uit de koppeltabel."""

    rij: int
    ifc_klassen: list[str]
    materiaal_bevat: Optional[str] = None
    typenaam_bevat: Optional[str] = None
    nlsfb_begint_met: Optional[str] = None
    calculatieregel_id: str
    hoeveelheidskolom: Optional[str] = None  # kolomletter; None = hoofdhoeveelheid
    meetwijze: str
    opmerking: Optional[str] = None


def _tekst(waarde) -> Optional[str]:
    if waarde is None:
        return None
    tekst = str(waarde).strip()
    return tekst or None


def _regel_id(waarde) -> Optional[str]:
    """Calculatieregel-id als tekst. Excel maakt van 21.10 vaak het getal 21.1: dat wordt weer 21.10."""
    if isinstance(waarde, (int, float)) and not isinstance(waarde, bool):
        return f"{float(waarde):.2f}"
    return _tekst(waarde)


def _bestaat_ifc_klasse(naam: str) -> bool:
    for schema in ("IFC4", "IFC2X3"):
        try:
            ifcopenshell.ifcopenshell_wrapper.schema_by_name(schema).declaration_by_name(naam)
            return True
        except RuntimeError:
            continue
    return False


def koppeltabel_instellingen(mapping_pad: Path | str) -> dict:
    mapping = laad_mapping(mapping_pad)
    if "koppeltabel" not in mapping:
        raise ValueError(f"{mapping_pad}: sectie 'koppeltabel' ontbreekt")
    return mapping["koppeltabel"]


def lees_koppeltabel(mapping_pad: Path | str, pad: Path | str,
                     regels: list[Calculatieregel]) -> tuple[list[KoppelRegel], list[str]]:
    """Lees de koppeltabel. Geeft de goede rijen en een melding per foute rij (die doet dan niet mee)."""
    inst = koppeltabel_instellingen(mapping_pad)
    kolommen: dict[str, str] = inst["kolommen"]
    per_id = {r.id: r for r in regels}
    wb = openpyxl.load_workbook(pad, read_only=True, data_only=True)
    try:
        if inst["tabblad"] not in wb.sheetnames:
            raise ValueError(f"Tabblad '{inst['tabblad']}' ontbreekt in {Path(pad).name}")
        rijen = list(wb[inst["tabblad"]].iter_rows(min_row=inst["kopregel"], values_only=True))
    finally:
        wb.close()
    kop = [_tekst(c) for c in (rijen[0] if rijen else [])]
    plek = {}
    for veld, naam in kolommen.items():
        if naam not in kop:
            raise ValueError(f"Kolom '{naam}' ontbreekt in de kopregel van tabblad '{inst['tabblad']}' "
                             f"({Path(pad).name}). Pas de Excel of config/excel_mapping.yaml aan.")
        plek[veld] = kop.index(naam)

    tabel: list[KoppelRegel] = []
    meldingen: list[str] = []
    for nr, rij in enumerate(rijen[1:], start=inst["kopregel"] + 1):
        waarde = {veld: (rij[i] if i < len(rij) else None) for veld, i in plek.items()}
        if all(_tekst(v) is None for v in waarde.values()):
            continue
        fout = _controleer(waarde, per_id)
        if isinstance(fout, str):
            meldingen.append(f"Rij {nr}: {fout}")
            continue
        regel, kolom = fout
        tabel.append(KoppelRegel(
            rij=nr, ifc_klassen=[k.strip() for k in str(waarde["ifc_klasse"]).split(",") if k.strip()],
            materiaal_bevat=_tekst(waarde.get("materiaal_bevat")), typenaam_bevat=_tekst(waarde.get("typenaam_bevat")),
            nlsfb_begint_met=_tekst(waarde.get("nlsfb_begint_met")), calculatieregel_id=regel.id,
            hoeveelheidskolom=kolom, meetwijze=_tekst(waarde["meetwijze"]), opmerking=_tekst(waarde.get("opmerking"))))
    return tabel, meldingen


def _controleer(waarde: dict, per_id: dict[str, Calculatieregel]):
    """Controleer één rij. Geeft een foutmelding (tekst), of (calculatieregel, kolomletter)."""
    klassen = [k.strip() for k in str(_tekst(waarde["ifc_klasse"]) or "").split(",") if k.strip()]
    if not klassen:
        return "geen IFC-klasse ingevuld."
    onbekend = [k for k in klassen if not _bestaat_ifc_klasse(k)]
    if onbekend:
        return f"onbekende IFC-klasse {', '.join(onbekend)}."
    rid = _regel_id(waarde["calculatieregel"])
    if rid not in per_id:
        return f"calculatieregel '{rid}' bestaat niet in de uittrekstaat."
    regel = per_id[rid]
    naam = _tekst(waarde.get("hoeveelheid"))
    if naam is None:
        kolom = regel.hoeveelheden[0]
    else:
        kolom = next((h for h in regel.hoeveelheden if h.naam.lower() == naam.lower()), None)
        if kolom is None:
            namen = ", ".join(f"'{h.naam}'" for h in regel.hoeveelheden)
            return f"calculatieregel {rid} heeft geen hoeveelheid '{naam}' (wel: {namen})."
    meetwijze = _tekst(waarde["meetwijze"])
    if meetwijze not in MEETWIJZEN:
        return f"onbekende meetwijze '{meetwijze}' (zie tabblad Meetwijzen)."
    if kolom.eenheid is not None and MEETWIJZEN[meetwijze].eenheid != kolom.eenheid:
        return (f"meetwijze '{meetwijze}' geeft {MEETWIJZEN[meetwijze].eenheid}, maar '{kolom.naam}' van "
                f"{rid} is in {kolom.eenheid}.")
    return regel, (None if kolom is regel.hoeveelheden[0] else kolom.kolom)


# --- automatisch voorstel -------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _supertypen(klasse: str) -> frozenset[str]:
    """De klasse en al haar bovenliggende klassen (IfcWallStandardCase -> IfcWall -> IfcBuildingElement ...)."""
    for schema in ("IFC4", "IFC2X3"):
        try:
            d = ifcopenshell.ifcopenshell_wrapper.schema_by_name(schema).declaration_by_name(klasse)
        except RuntimeError:
            continue
        uit = set()
        while d is not None:
            uit.add(d.name())
            d = d.supertype()
        return frozenset(uit)
    return frozenset({klasse})


def past(regel: KoppelRegel, el: Element) -> bool:
    """Past een rij van de koppeltabel op dit element? Alle ingevulde voorwaarden moeten kloppen.

    - IFC-klasse: het element is van die klasse of een subklasse ervan;
    - materiaal / typenaam: de tekst komt erin voor (hoofdletters maken niet uit); leeg element = past niet;
    - NL-SfB: de code van het element begint met de opgegeven code.
    """
    if not _supertypen(el.ifc_klasse) & set(regel.ifc_klassen):
        return False
    for voorwaarde, waarde in ((regel.materiaal_bevat, el.materiaal), (regel.typenaam_bevat, el.type_naam)):
        if voorwaarde and (not waarde or voorwaarde.lower() not in waarde.lower()):
            return False
    if regel.nlsfb_begint_met and not (el.nlsfb or "").startswith(regel.nlsfb_begint_met):
        return False
    return True


def stel_koppelingen_voor(elementen: list[Element], tabel: list[KoppelRegel]) -> list[Koppeling]:
    """Automatisch voorstel: per element de koppelingen van alle rijen die erop passen.

    Onderdelen (bijv. lagen van een wand) worden niet los gekoppeld: het element als geheel telt.
    Twee rijen met dezelfde regel en hoeveelheid geven één koppeling (de eerste rij wint).
    """
    uit: dict[tuple, Koppeling] = {}
    for el in elementen:
        if el.onderdeel_van:
            continue
        for regel in tabel:
            if past(regel, el):
                k = Koppeling(global_id=el.global_id, calculatieregel_id=regel.calculatieregel_id,
                              hoeveelheidskolom=regel.hoeveelheidskolom, meetwijze=regel.meetwijze,
                              bron=Koppelbron.automatisch)
                uit.setdefault(k.sleutel, k)
    return list(uit.values())


def koppelstatus(elementen: list[Element], koppelingen: list[Koppeling], handmatig: set[str]) -> dict[str, str]:
    """Status per element (zonder onderdelen): "handmatig", "automatisch" of "niet gekoppeld".

    "Niet gekoppeld" = telt niet mee in de uittrekstaat: ook als de calculator handmatig alle koppelingen
    van het element heeft weggehaald.
    """
    gekoppeld = {k.global_id for k in koppelingen}
    uit = {}
    for el in elementen:
        if el.onderdeel_van:
            continue
        if el.global_id not in gekoppeld:
            uit[el.global_id] = "niet gekoppeld"
        else:
            uit[el.global_id] = "handmatig" if el.global_id in handmatig else "automatisch"
    return uit
