"""IFC-bestand inlezen: elementen en importrapport.

Een IFC-model wordt alleen gelezen, nooit opgeslagen. Per element halen we de gegevens die de
calculatie nodig heeft (klasse, naam, type, materiaal, verdieping). Het importrapport telt wat er
in het model zit en somt op wat ontbreekt, zodat een modelfout herkend wordt als modelfout.

Wat telt als element: alle fysieke onderdelen (IfcElement), behalve sparingen en andere
"features" (IfcFeatureElement) en virtuele elementen (IfcVirtualElement).

Onderdelen van een element (bijv. de lagen van een wand, IfcBuildingElementPart) worden wel ingelezen
(voor de 3D-weergave), maar tellen niet los: het element als geheel telt (Bastiaan, 09-12-2026).
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Optional

import ifcopenshell
import ifcopenshell.util.classification as uc
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as uu
from pydantic import BaseModel, Field

from backend.app.datamodel import Element

UITGESLOTEN_KLASSEN = ("IfcFeatureElement", "IfcVirtualElement")

EENHEID_AFKORTING = {("MILLI", "METRE"): "mm", ("CENTI", "METRE"): "cm", (None, "METRE"): "m",
                     ("DECI", "METRE"): "dm"}


class IfcLeesFout(Exception):
    """Het bestand kan niet als IFC-model gelezen worden. De melding is in gewoon Nederlands."""


class ElementVerwijzing(BaseModel):
    """Kort overzicht van een element in een lijst van het importrapport."""

    global_id: str
    ifc_klasse: str
    naam: Optional[str] = None


class VerdiepingInfo(BaseModel):
    global_id: str
    naam: Optional[str] = None
    hoogte: Optional[float] = None  # peil in meters
    aantal_elementen: int = 0


class Importrapport(BaseModel):
    bestand: str
    schema_naam: str
    lengte_eenheid: str
    aantal_elementen: int  # zonder de onderdelen
    aantal_onderdelen: int = 0  # onderdelen van elementen (bijv. lagen), tellen niet los
    per_klasse: dict[str, int]
    verdiepingen: list[VerdiepingInfo]
    zonder_geometrie: list[ElementVerwijzing] = Field(default_factory=list)
    # zelf geen 3D-vorm, maar wel onderdelen met een vorm (bijv. een wand die in lagen is opgesplitst)
    vorm_in_onderdelen: list[ElementVerwijzing] = Field(default_factory=list)
    zonder_materiaal: list[ElementVerwijzing] = Field(default_factory=list)
    zonder_verdieping: list[ElementVerwijzing] = Field(default_factory=list)


class IfcModel:
    """Een ingelezen IFC-model: het open bestand, de elementen en het importrapport."""

    def __init__(self, pad: Path, bestand: ifcopenshell.file, elementen: list[Element], rapport: Importrapport):
        self.pad = pad
        self.bestand = bestand
        self.elementen = elementen
        self.rapport = rapport
        self._per_id = {e.global_id: e for e in elementen}

    @property
    def schema_naam(self) -> str:
        return self.rapport.schema_naam

    def element(self, global_id: str) -> Element:
        return self._per_id[global_id]

    def ifc_element(self, global_id: str) -> ifcopenshell.entity_instance:
        return self.bestand.by_guid(global_id)


def _tekst(waarde) -> Optional[str]:
    if waarde is None:
        return None
    tekst = str(waarde).strip()
    return tekst or None


def materiaal_naam(el: ifcopenshell.entity_instance) -> Optional[str]:
    """Naam van het materiaal van een element.

    - Eén materiaal: de naam van dat materiaal (bijv. "Beton C30/37").
    - Een laagopbouw (bijv. spouwmuur): de naam van de opbouw; heeft die geen naam, dan de
      materialen van de lagen achter elkaar ("Kalkzandsteen / Isolatie").
    - Ook overgenomen van het type als het element zelf niets heeft.
    """
    mat = ue.get_material(el, should_skip_usage=True, should_inherit=True)
    if mat is None:
        return None
    if mat.is_a("IfcMaterial"):
        return _tekst(mat.Name)
    if mat.is_a("IfcMaterialLayerSet"):
        return _tekst(mat.LayerSetName) or _samen(l.Material for l in mat.MaterialLayers)
    if mat.is_a("IfcMaterialList"):
        return _samen(mat.Materials)
    # IFC4: constituent set / profile set
    for attr, onderdelen in (("MaterialConstituents", "Material"), ("MaterialProfiles", "Material")):
        if hasattr(mat, attr):
            return _tekst(getattr(mat, "Name", None)) or _samen(getattr(d, onderdelen) for d in getattr(mat, attr) or [])
    return _tekst(getattr(mat, "Name", None))


def _samen(materialen) -> Optional[str]:
    namen = [_tekst(m.Name) for m in materialen if m is not None]
    namen = [n for n in namen if n]
    return " / ".join(dict.fromkeys(namen)) or None


def verdieping_van(el: ifcopenshell.entity_instance) -> Optional[ifcopenshell.entity_instance]:
    """De verdieping (IfcBuildingStorey) waar een element bij hoort.

    Ook als het element in een ruimte staat, of onderdeel is van een groter geheel (bijv. een
    traparm in een trap): dan zoeken we omhoog tot we een verdieping vinden.
    """
    huidig, gezien = el, set()
    while huidig is not None and huidig.id() not in gezien:
        gezien.add(huidig.id())
        if huidig.is_a("IfcBuildingStorey"):
            return huidig
        volgende = ue.get_container(huidig) if huidig.is_a("IfcElement") else None
        huidig = volgende or ue.get_aggregate(huidig)
    return None


# Representaties die geen 3D-vorm zijn (alleen een as, een omtrek op de grond, een omhullende, tekst).
GEEN_VORM = {"Axis", "FootPrint", "Box", "Annotation", "Profile", "Reference", "Clearance", "Lighting",
             "CoG", "Survey"}


def heeft_geometrie(el: ifcopenshell.entity_instance) -> bool:
    """Heeft het element zelf een 3D-vorm? Alleen een as of plattegrondlijn telt niet."""
    rep = el.Representation
    return bool(rep is not None and rep.Representations and any(
        r.Items and r.RepresentationIdentifier not in GEEN_VORM for r in rep.Representations))


def onderdelen(el: ifcopenshell.entity_instance) -> list:
    """De onderdelen waarin een element is opgesplitst (bijv. lagen van een wand: IfcBuildingElementPart)."""
    return [o for rel in (getattr(el, "IsDecomposedBy", None) or []) for o in rel.RelatedObjects
            if o.is_a("IfcElement")]


def nlsfb_code(el: ifcopenshell.entity_instance) -> Optional[str]:
    """NL-SfB-code van een element (BIM basis ILS), uit een classificatie met "SfB" in de naam.

    Heeft het element zelf geen code, dan die van zijn type.
    """
    for ref in sorted(uc.get_references(el, should_inherit=True), key=lambda r: r.id()):
        systeem = uc.get_classification(ref)
        if systeem is not None and "sfb" in (getattr(systeem, "Name", None) or "").lower():
            code = getattr(ref, "Identification", None) if ref.is_a("IfcClassificationReference") else None
            code = code or getattr(ref, "ItemReference", None)  # IFC2x3
            if _tekst(code):
                return _tekst(code)
    return None


def onderdeel_van(el: ifcopenshell.entity_instance) -> Optional[ifcopenshell.entity_instance]:
    """Het element waar dit element een onderdeel van is (bijv. de wand van een laag), of None."""
    for rel in getattr(el, "Decomposes", None) or []:
        ouder = rel.RelatingObject
        if ouder.is_a("IfcElement") and is_element(ouder):
            return ouder
    return None


def lengte_eenheid(f: ifcopenshell.file) -> str:
    eenheid = uu.get_project_unit(f, "LENGTHUNIT")
    if eenheid is None:
        return "onbekend"
    if eenheid.is_a("IfcSIUnit"):
        return EENHEID_AFKORTING.get((eenheid.Prefix, eenheid.Name), f"{eenheid.Prefix or ''}{eenheid.Name}".lower())
    return _tekst(getattr(eenheid, "Name", None)) or "onbekend"


def is_element(el: ifcopenshell.entity_instance) -> bool:
    return not any(el.is_a(k) for k in UITGESLOTEN_KLASSEN)


def open_ifc(pad: Path | str) -> ifcopenshell.file:
    pad = Path(pad)
    if not pad.is_file():
        raise IfcLeesFout(f"Bestand '{pad.name}' niet gevonden.")
    with pad.open("rb") as bestand:
        begin = bestand.read(64).lstrip(b"\xef\xbb\xbf \r\n\t")
    if not begin.startswith(b"ISO-10303-21"):
        raise IfcLeesFout(f"'{pad.name}' is geen geldig IFC-bestand (het begint niet met 'ISO-10303-21').")
    try:
        return ifcopenshell.open(str(pad))
    except Exception as fout:  # IfcOpenShell geeft verschillende fouttypen per soort probleem
        raise IfcLeesFout(f"'{pad.name}' is geen geldig IFC-bestand ({type(fout).__name__}: {fout}).") from fout


def lees_ifc(pad: Path | str) -> IfcModel:
    """Lees een IFC-bestand: elementen met hun gegevens en het importrapport."""
    pad = Path(pad)
    f = open_ifc(pad)
    schema = f.schema
    if schema not in ("IFC2X3", "IFC4", "IFC4X3", "IFC4X3_ADD2"):
        raise IfcLeesFout(f"'{pad.name}': IFC-versie {schema} wordt niet ondersteund (wel IFC2x3 en IFC4).")

    elementen: list[Element] = []
    zonder_geo, zonder_mat, zonder_verd, in_onderdelen = [], [], [], []
    per_verdieping: Counter[int] = Counter()
    for el in f.by_type("IfcElement"):
        if not is_element(el):
            continue
        typ = ue.get_type(el)
        verdieping = verdieping_van(el)
        ouder = onderdeel_van(el)
        element = Element(global_id=el.GlobalId, ifc_klasse=el.is_a(), naam=_tekst(el.Name),
                          type_naam=_tekst(typ.Name) if typ is not None else None,
                          materiaal=materiaal_naam(el),
                          verdieping=_tekst(verdieping.Name) if verdieping is not None else None,
                          onderdeel_van=ouder.GlobalId if ouder is not None else None,
                          nlsfb=nlsfb_code(el))
        elementen.append(element)
        if ouder is not None:
            continue  # een onderdeel telt niet los mee in het rapport
        verwijzing = ElementVerwijzing(global_id=el.GlobalId, ifc_klasse=el.is_a(), naam=element.naam)
        if not heeft_geometrie(el):
            if any(heeft_geometrie(o) for o in onderdelen(el)):
                in_onderdelen.append(verwijzing)
            else:
                zonder_geo.append(verwijzing)
        if element.materiaal is None:
            zonder_mat.append(verwijzing)
        if verdieping is None:
            zonder_verd.append(verwijzing)
        else:
            per_verdieping[verdieping.id()] += 1

    schaal = uu.calculate_unit_scale(f)  # projecteenheid -> meter
    verdiepingen = [
        VerdiepingInfo(global_id=v.GlobalId, naam=_tekst(v.Name),
                       hoogte=round(v.Elevation * schaal, 6) if v.Elevation is not None else None,
                       aantal_elementen=per_verdieping.get(v.id(), 0))
        for v in f.by_type("IfcBuildingStorey")
    ]
    verdiepingen.sort(key=lambda v: (v.hoogte is None, v.hoogte or 0.0, v.naam or ""))

    rapport = Importrapport(
        bestand=pad.name, schema_naam=schema, lengte_eenheid=lengte_eenheid(f),
        aantal_elementen=sum(e.onderdeel_van is None for e in elementen),
        aantal_onderdelen=sum(e.onderdeel_van is not None for e in elementen),
        per_klasse=dict(sorted(Counter(e.ifc_klasse for e in elementen if e.onderdeel_van is None).items())),
        verdiepingen=verdiepingen,
        zonder_geometrie=zonder_geo, zonder_materiaal=zonder_mat, zonder_verdieping=zonder_verd,
        vorm_in_onderdelen=in_onderdelen,
    )
    return IfcModel(pad, f, elementen, rapport)
