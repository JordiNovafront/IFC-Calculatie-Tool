"""Maten per element: de rekenregels van fase 1.

Uitgangspunt (Bastiaan, 02-12-2026): voorlopig overal **bruto** rekenen. De sparingen worden per
element apart opgegeven (maat, oppervlak, volume, dagkanten) en **netto = bruto min de sparingen**.
Ter controle rekent de tool netto ook uit de geometrie mét sparingen; wijken die meer dan 1 % af,
dan krijgt het element een waarschuwing.

Antwoorden Bastiaan (09-12-2026): een element in lagen telt als één element (maten van de lagen
samen); een gat in de vorm van een vloer telt als sparing (bruto = met het gat dicht, de rand van het
gat hoort niet bij de omtrek); zijvlak van een balk = alleen de zijkanten; bij een voorzetwand waarvan
alleen de afwerkplaat getekend is, geldt de wanddikte uit het IFC (regelwerk + plaat).

Maten worden genomen langs de eigen richting van het element: de lengte van een wand loopt langs
de wand, ook als die schuin in de plattegrond staat. De hoogte is altijd verticaal.

Elke rekenregel hieronder is een losse functie met een Nederlandse naam. De geometrie komt als
driehoeken uit IfcOpenShell, in meters, in "elementassen": x = lengterichting, y = dwars, z = omhoog.
"""
from __future__ import annotations

import multiprocessing
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import yaml
from pydantic import BaseModel, Field

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.placement as up
import ifcopenshell.util.unit as uu

from backend.app.ifc.inlezen import IfcModel, onderdelen

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PAD = ROOT / "config" / "ifc_hoeveelheden.yaml"

TOLERANTIE_NETTO = 0.01  # 1 %: grens voor de controle netto (formule) tegen netto (geometrie)
RICHTING = 0.999  # cos van de hoek waaronder een vlak als "recht naar voren/boven" telt
SCHUIN = 0.1  # vlakken met |nz| kleiner dan dit gelden als verticaal (zijvlak)

LABELS: dict[str, tuple[str, str]] = {
    "aantal": ("Aantal", "st"),
    "lengte": ("Lengte", "m"),
    "breedte": ("Breedte", "m"),
    "hoogte": ("Hoogte", "m"),
    "dikte": ("Dikte", "m"),
    "volume_bruto": ("Volume bruto", "m3"),
    "volume_netto": ("Volume netto (bruto − sparingen)", "m3"),
    "zijvlak_bruto_per_zijde": ("Zijvlak bruto, 1 zijde", "m2"),
    "zijvlak_netto_per_zijde": ("Zijvlak netto, 1 zijde (bruto − sparingen)", "m2"),
    "zijvlak_rondom": ("Zijvlak rondom", "m2"),
    "zijvlak_zijkanten": ("Zijvlak, beide zijkanten (zonder onder-, bovenkant en koppen)", "m2"),
    "bovenvlak": ("Bovenvlak bruto", "m2"),
    "bovenvlak_netto": ("Bovenvlak netto (bruto − sparingen)", "m2"),
    "omtrek": ("Omtrek", "m1"),
    "oppervlak": ("Oppervlak buitenmaat", "m2"),
    "totaal_oppervlak_bruto": ("Totaal oppervlak bruto", "m2"),
    "totaal_oppervlak_netto": ("Totaal oppervlak netto (incl. dagkanten)", "m2"),
}


# --- uitkomsten ---------------------------------------------------------------------------------

class SparingMaten(BaseModel):
    """Een sparing in een element, zoals die van de bruto maten wordt afgetrokken."""

    global_id: str
    naam: Optional[str] = None
    breedte: float  # m, binnen het element
    hoogte: float  # m (bij een vloer: de andere richting in het vlak)
    oppervlak: float  # m2 (breedte x hoogte)
    volume: float  # m3 van het element dat de sparing weghaalt
    dagkanten: float  # m2: de zijkanten van de sparing in het element
    gevuld_met: Optional[str] = None  # naam van het kozijn/de deur in de sparing
    # het gat zit al in de vorm van het element (zo geëxporteerd, of een gat in een vloer zonder losse
    # sparing): bruto is dan vorm + deze sparing
    al_in_vorm: bool = False


class Vergelijking(BaseModel):
    """Eigen berekening naast de base quantity uit het IFC."""

    maat: str
    eigen: float
    ifc_naam: Optional[str] = None
    ifc_waarde: Optional[float] = None
    afwijking_procent: Optional[float] = None  # (IFC − eigen) / eigen x 100


class Vlak(BaseModel):
    """Eén plat vlak van een element (alle driehoeken in hetzelfde vlak samen), voor "vlak meten"."""

    normaal: tuple[float, float, float]  # richting in wereldassen van het IFC (z omhoog)
    bruto: float  # m2, zonder sparingen
    netto: float  # m2, zoals het element er met sparingen uitziet


class ElementMaten(BaseModel):
    global_id: str
    soort: str
    waarden: dict[str, float] = Field(default_factory=dict)
    eenheden: dict[str, str] = Field(default_factory=dict)
    labels: dict[str, str] = Field(default_factory=dict)
    sparingen: list[SparingMaten] = Field(default_factory=list)
    vergelijking: list[Vergelijking] = Field(default_factory=list)
    waarschuwingen: list[str] = Field(default_factory=list)
    vlakken: list[Vlak] = Field(default_factory=list)


# --- configuratie -------------------------------------------------------------------------------

def laad_config(pad: Path = CONFIG_PAD) -> dict:
    data = yaml.safe_load(Path(pad).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("versie") != 1:
        raise ValueError(f"{pad}: onbekende of ontbrekende versie (verwacht: versie: 1)")
    return data


def soort_van(el: ifcopenshell.entity_instance, config: dict) -> str:
    """Soort element (wand, vloer, kolom, balk, kozijn of overig), volgens config/ifc_hoeveelheden.yaml."""
    for soort, klassen in config["soorten"].items():
        if any(el.is_a(k) for k in klassen):
            return soort
    return "overig"


# --- geometrie ----------------------------------------------------------------------------------

@dataclass
class Vorm:
    """Driehoeken van een element in elementassen (meters)."""

    punten: np.ndarray  # (n, 3)
    driehoeken: np.ndarray  # (m, 3) indexen
    # per driehoek het deel van het oppervlak dat aan de buitenkant ligt (1 = alles). Kleiner dan 1 bij
    # een element in lagen: waar twee lagen tegen elkaar liggen, is dat geen buitenvlak.
    gewicht: Optional[np.ndarray] = None

    @property
    def vlakvectoren(self) -> np.ndarray:
        """Per driehoek: normaal x oppervlak (lengte van de vector = oppervlak in m2)."""
        a, b, c = (self.punten[self.driehoeken[:, i]] for i in range(3))
        v = np.cross(b - a, c - a) / 2.0
        return v if self.gewicht is None else v * self.gewicht[:, None]

    @property
    def min(self) -> np.ndarray:
        return self.punten.min(0)

    @property
    def max(self) -> np.ndarray:
        return self.punten.max(0)


def elementassen(el: ifcopenshell.entity_instance) -> np.ndarray:
    """Draaimatrix van wereld- naar elementassen: x langs het element (horizontaal), z omhoog."""
    x = np.array([1.0, 0.0, 0.0])
    if el.ObjectPlacement is not None:
        matrix = up.get_local_placement(el.ObjectPlacement)
        kandidaat = np.array([matrix[0, 0], matrix[1, 0], 0.0])
        if np.linalg.norm(kandidaat) < 1e-6:  # x-as staat verticaal: neem de y-as
            kandidaat = np.array([matrix[0, 1], matrix[1, 1], 0.0])
        if np.linalg.norm(kandidaat) > 1e-6:
            x = kandidaat / np.linalg.norm(kandidaat)
    z = np.array([0.0, 0.0, 1.0])
    y = np.cross(z, x)
    return np.vstack([x, y, z])


def balkassen(el: ifcopenshell.entity_instance, punten: np.ndarray) -> np.ndarray:
    """Elementassen van een balk: x langs de balk zelf, z zo veel mogelijk omhoog.

    De plaatsing van een balk ligt niet altijd langs de balk (vaak loopt de balk langs de lokale
    z- of y-as). We nemen daarom van de drie assen van de plaatsing de as waarlangs het element het
    langst is. Bij een schuine balk wordt de lengte dus langs de helling gemeten.
    """
    if el.ObjectPlacement is None or len(punten) == 0:
        return elementassen(el)
    matrix = up.get_local_placement(el.ObjectPlacement)[:3, :3]
    kandidaten = [matrix[:, i] / np.linalg.norm(matrix[:, i]) for i in range(3)]
    lengtes = [float(np.ptp(punten @ a)) for a in kandidaten]
    x = kandidaten[int(np.argmax(lengtes))]
    omhoog = np.array([0.0, 0.0, 1.0])
    z = omhoog - np.dot(omhoog, x) * x
    if np.linalg.norm(z) < 1e-6:  # balk staat rechtop: gewone elementassen
        return elementassen(el)
    z /= np.linalg.norm(z)
    return np.vstack([x, np.cross(z, x), z])


def _vorm(ruw: tuple[np.ndarray, np.ndarray], assen: np.ndarray, gewicht: Optional[np.ndarray] = None) -> Vorm:
    punten, driehoeken = ruw
    return Vorm(punten @ assen.T, driehoeken, gewicht)


def _vlaksleutels(punten: np.ndarray, driehoeken: np.ndarray):
    """Per driehoek: oppervlak, normaal en sleutel (richting en afstand afgerond op 3 decimalen)."""
    a, b, c = (punten[driehoeken[:, i]] for i in range(3))
    v = np.cross(b - a, c - a) / 2.0
    opp = np.linalg.norm(v, axis=1)
    n = np.divide(v, opp[:, None], out=np.zeros_like(v), where=opp[:, None] > 1e-12)
    d = np.einsum("ij,ij->i", n, a)
    sleutels = np.column_stack([np.round(n, 3), np.round(d, 3)]) + 0.0
    return opp, n, sleutels


def samengevoegde_vorm(delen: list[tuple[np.ndarray, np.ndarray]]) -> tuple[tuple[np.ndarray, np.ndarray], np.ndarray]:
    """De vormen van de onderdelen (bijv. lagen van een wand) samen als één element.

    Bastiaan (09-12-2026): een element in lagen telt als één element. Waar twee lagen tegen elkaar
    liggen (twee vlakken in hetzelfde vlak, met de buitenkant naar elkaar toe) is geen buitenvlak:
    dat oppervlak telt niet mee. Is het ene vlak groter dan het andere (bijv. een laag die verder
    doorloopt), dan telt alleen het verschil. Het volume is gewoon de som van de lagen.
    Geeft (punten, driehoeken) en per driehoek het gewicht (deel dat buitenvlak is).
    """
    punten, driehoeken, deel, verschuiving = [], [], [], 0
    for i, (p, d) in enumerate(delen):
        punten.append(p)
        driehoeken.append(d + verschuiving)
        deel.append(np.full(len(d), i))
        verschuiving += len(p)
    P = np.vstack(punten)
    D = np.vstack(driehoeken).astype(int)
    deel_van = np.concatenate(deel)
    opp, _, sleutels = _vlaksleutels(P, D)
    groepen: dict[tuple, list[int]] = defaultdict(list)
    for i, sleutel in enumerate(map(tuple, sleutels)):
        if opp[i] > 1e-12:
            groepen[sleutel].append(i)
    gewicht = np.ones(len(D))
    for sleutel, idx in groepen.items():
        tegen = tuple(float(-x) + 0.0 for x in sleutel)
        if tegen not in groepen or sleutel > tegen:  # elk paar één keer
            continue
        idx2 = groepen[tegen]
        if len(set(deel_van[idx]) | set(deel_van[idx2])) < 2:  # binnen één laag: geen raakvlak
            continue
        a1, a2 = float(opp[idx].sum()), float(opp[idx2].sum())
        overlap = min(a1, a2)
        gewicht[idx] = (a1 - overlap) / a1
        gewicht[idx2] = (a2 - overlap) / a2
    return (P, D), gewicht


# --- rekenregels: volume en vlakken ------------------------------------------------------------

def volume(vorm: Vorm) -> float:
    """Inhoud van het element in m3, uit de echte 3D-vorm."""
    a, b, c = (vorm.punten[vorm.driehoeken[:, i]] for i in range(3))
    return float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


def zijvlak_per_zijde(vorm: Vorm) -> float:
    """Zijvlak van een wand aan één kant, in m2.

    We tellen de vlakken die recht naar voren kijken (dwars op de wand) en die recht naar achteren
    kijken, en nemen de grootste van de twee. Kopse kanten en boven-/onderkant tellen niet mee.
    Bij een wand in lagen tellen alleen de vlakken die je van buiten ziet (niet de vlakken aan de spouw).
    """
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    ny = np.divide(v[:, 1], opp, out=np.zeros_like(opp), where=opp > 0)
    zijden = []
    for teken in (1.0, -1.0):
        kant = np.flatnonzero(teken * ny > RICHTING)
        if vorm.gewicht is not None:
            kant = [i for i in kant if not _straal_raakt(vorm, vorm.punten[vorm.driehoeken[i]].mean(0),
                                                         np.array([0.0, teken, 0.0]))]
        zijden.append(float(opp[kant].sum()))
    return max(zijden)


def zijvlak_rondom(vorm: Vorm) -> float:
    """Alle verticale buitenvlakken samen, in m2.

    Kolom: omtrek x hoogte (Bastiaan: rondom). Vloer: de kant van de vloer (omtrek x dikte).
    """
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    nz = np.divide(v[:, 2], opp, out=np.zeros_like(opp), where=opp > 0)
    return float(opp[np.abs(nz) < SCHUIN].sum())


def zijvlak_zijkanten(vorm: Vorm) -> float:
    """Zijvlak van een balk in m2: alleen de twee zijkanten (Bastiaan, 09-12-2026).

    Telt de verticale vlakken langs de balk. Niet mee: onderkant, bovenkant en de kopse kanten.
    (De base quantity OuterSurfaceArea in het IFC telt rondom; die vergelijken we dus niet.)
    """
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    n = np.divide(v, opp[:, None], out=np.zeros_like(v), where=opp[:, None] > 0)
    return float(opp[(np.abs(n[:, 2]) < SCHUIN) & (np.abs(n[:, 0]) < SCHUIN)].sum())


def bovenvlak(vorm: Vorm) -> float:
    """Alle vlakken die naar boven kijken, in m2 (bij een schuin dak het echte schuine oppervlak).

    Bruto gemeten: bij een wand alleen de bovenkant, niet de borstwering in een sparing.
    """
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    nz = np.divide(v[:, 2], opp, out=np.zeros_like(opp), where=opp > 0)
    return float(opp[nz > SCHUIN].sum())


def plaatrichting(vorm: Vorm) -> np.ndarray:
    """Richting loodrecht op een plaat (vloer, dak): de normaal van het grootste platte vlak."""
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    ok = opp > 1e-12
    n = v[ok] / opp[ok, None]
    n = np.where(n[:, 2:3] < 0, -n, n)  # boven- en onderkant tellen als dezelfde richting
    sleutels, terug = np.unique(np.round(n, 3), axis=0, return_inverse=True)
    totaal = np.bincount(terug.reshape(-1), weights=opp[ok])
    richting = sleutels[int(np.argmax(totaal))].astype(float)
    return richting / np.linalg.norm(richting)


def dikte_plaat(vorm: Vorm) -> float:
    """Dikte van een vloer of dak in m, loodrecht op het plaatvlak gemeten.

    Bij een vlakke vloer is dat gewoon de hoogte; bij een schuin dak de echte plaatdikte (niet de
    hoogte inclusief de helling). Bij een plaat met afschot: de grootste dikte.
    """
    return float(np.ptp(vorm.punten @ plaatrichting(vorm)))


def _bovenkant_plaat(vorm: Vorm) -> np.ndarray:
    """Welke driehoeken bij de bovenkant van een vloer of dak horen (zonder de kopse kanten)."""
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    n = np.divide(v, opp[:, None], out=np.zeros_like(v), where=opp[:, None] > 0)
    niet_kops = np.abs(n @ plaatrichting(vorm)) > SCHUIN
    return (n[:, 2] > SCHUIN) & niet_kops


def bovenvlak_plaat(vorm: Vorm) -> float:
    """Bovenvlak van een vloer of dak in m2: vlakken die naar boven kijken, zonder de kopse kanten.

    Bij een schuin dak kijkt de kopse kant aan de onderkant ook een beetje omhoog; die staat haaks op
    het dakvlak en telt dus niet mee.
    """
    return float(np.linalg.norm(vorm.vlakvectoren, axis=1)[_bovenkant_plaat(vorm)].sum())


def totaal_oppervlak(vorm: Vorm) -> float:
    """Het oppervlak van alle buitenvlakken samen (boven, onder, zijkanten, koppen), in m2."""
    return float(np.linalg.norm(vorm.vlakvectoren, axis=1).sum())


def _randen(vorm: Vorm, masker: np.ndarray) -> tuple[list[np.ndarray], float]:
    """Randen van een groep driehoeken (bijv. het bovenvlak): (gesloten lussen, totale lengte in de plattegrond).

    Een rand is een zijde die maar bij één driehoek van de groep hoort. Punten op dezelfde plek in de
    plattegrond tellen als één punt: driehoeken delen niet altijd hun hoekpunten, en bij een vloer met
    afschot in treden is de overgang tussen twee hoogtes geen rand van de vloer.
    """
    groep = vorm.driehoeken[masker]
    if len(groep) == 0:
        return [], 0.0
    _, uniek = np.unique(np.round(vorm.punten[:, :2], 4), axis=0, return_inverse=True)
    uniek = uniek.reshape(-1)
    randen = np.sort(np.concatenate([uniek[groep[:, [0, 1]]], uniek[groep[:, [1, 2]]], uniek[groep[:, [2, 0]]]]), axis=1)
    rand, aantal = np.unique(randen, axis=0, return_counts=True)
    buiten = [tuple(map(int, r)) for r in rand[aantal == 1]]
    plek: dict[int, int] = {}
    for i, u in enumerate(uniek):
        plek.setdefault(int(u), i)
    punt = {u: vorm.punten[i] for u, i in plek.items()}
    lengte = float(sum(np.linalg.norm(punt[q][:2] - punt[p][:2]) for p, q in buiten))

    buren: dict[int, list[int]] = defaultdict(list)
    for p, q in buiten:
        buren[p].append(q)
        buren[q].append(p)
    gebruikt: set[tuple[int, int]] = set()
    lussen = []
    for p, q in buiten:
        if (p, q) in gebruikt:
            continue
        gebruikt.add((p, q))
        lus, huidig = [p], q
        while huidig != p:
            lus.append(huidig)
            volgende = next((n for n in buren[huidig] if (min(huidig, n), max(huidig, n)) not in gebruikt), None)
            if volgende is None:
                lus = []  # niet gesloten
                break
            gebruikt.add((min(huidig, volgende), max(huidig, volgende)))
            huidig = volgende
        if len(lus) >= 3:
            lussen.append(np.array([punt[u] for u in lus]))
    return lussen, lengte


def _binnen(punt: np.ndarray, lus: np.ndarray) -> bool:
    """Ligt het punt (plattegrond) binnen de lus? Straal-methode."""
    x, y = punt[0], punt[1]
    binnen = False
    for (x0, y0), (x1, y1) in zip(lus[:, :2], np.roll(lus[:, :2], -1, axis=0)):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            binnen = not binnen
    return binnen


def _straal_raakt(vorm: Vorm, punt: np.ndarray, richting: np.ndarray, marge: float = 1e-4) -> bool:
    """Raakt een straal vanuit het punt in de richting (verder dan de marge) een vlak van het element?"""
    a, b, c = (vorm.punten[vorm.driehoeken[:, i]] for i in range(3))
    e1, e2 = b - a, c - a
    h = np.cross(richting, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-12
    s_ = punt - a
    u = np.divide(np.einsum("ij,ij->i", s_, h), det, out=np.full(len(det), -1.0), where=ok)
    q = np.cross(s_, e1)
    v = np.divide(q @ richting, det, out=np.full(len(det), -1.0), where=ok)
    t = np.divide(np.einsum("ij,ij->i", q, e2), det, out=np.full(len(det), -1.0), where=ok)
    return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > marge)).any())


def _lijn_raakt(vorm: Vorm, punt: np.ndarray, as_: int) -> bool:
    """Raakt een rechte lijn door het punt, evenwijdig aan as 0/1/2, een vlak van het element?"""
    richting = np.zeros(3)
    richting[as_] = 1.0
    a, b, c = (vorm.punten[vorm.driehoeken[:, i]] for i in range(3))
    e1, e2 = b - a, c - a
    h = np.cross(richting, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-12
    s_ = punt - a
    u = np.divide(np.einsum("ij,ij->i", s_, h), det, out=np.full(len(det), -1.0), where=ok)
    v = np.divide(np.cross(s_, e1) @ richting, det, out=np.full(len(det), -1.0), where=ok)
    return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1)).any())


def _gaten(vorm: Vorm, lussen: list[np.ndarray]) -> list[np.ndarray]:
    """Echte gaten in het vlak: een lus binnen een andere lus, waar je van boven dwars doorheen kijkt.

    Een lus binnen een andere lus is niet altijd een gat (bijv. een verhoogd deel of een trede). Het
    telt alleen als een verticale lijn door het gat het element nergens raakt.
    """
    uit = []
    for i, lus in enumerate(lussen):
        midden = lus.mean(0)
        if not _binnen(midden, lus) or not any(j != i and _binnen(midden, m) for j, m in enumerate(lussen)):
            continue
        if not _lijn_raakt(vorm, midden, 2):
            uit.append(lus)
    return uit


def _lusoppervlak(lus: np.ndarray) -> float:
    """Oppervlak binnen een vlakke lus in m2 (ook als die schuin ligt)."""
    return float(np.linalg.norm(np.cross(lus, np.roll(lus, -1, axis=0)).sum(0)) / 2.0)


def _luslengte(lus: np.ndarray, alleen_plattegrond: bool = False) -> float:
    d = np.roll(lus, -1, axis=0) - lus
    return float(np.linalg.norm(d[:, :2] if alleen_plattegrond else d, axis=1).sum())


def omtrek_bovenaanzicht(vorm: Vorm) -> float:
    """Omtrek van het element van bovenaf gezien, in m1 (bij een vloer: de vloerrand).

    We nemen de randen van het bovenvlak en meten hun lengte in de plattegrond. De rand van een gat
    in het vlak telt niet mee (Bastiaan, 09-12-2026: "nee de omtrek niet rekenen").
    """
    v = vorm.vlakvectoren
    opp = np.linalg.norm(v, axis=1)
    nz = np.divide(v[:, 2], opp, out=np.zeros_like(opp), where=opp > 0)
    lussen, lengte = _randen(vorm, nz > SCHUIN)
    return lengte - sum(_luslengte(g, alleen_plattegrond=True) for g in _gaten(vorm, lussen))


def gaten_in_vloer(vorm: Vorm, lagen: Optional[list[Vorm]] = None) -> list[tuple[float, float, float, float, np.ndarray]]:
    """Gaten in de vorm van een vloer of dak zelf (zonder losse sparing).

    Bastiaan (09-12-2026): zo'n gat telt als sparing. Per gat: (breedte, lengte in de andere richting,
    oppervlak m2, omtrek m1, midden). Oppervlak en omtrek in het vlak van de plaat.
    Vloer in lagen: we zoeken de gaten per laag. Een gat telt alleen als het door alle lagen gaat; is
    het gat niet in elke laag even groot, dan telt het grootste.
    """
    kandidaten = []
    for laag in lagen or [vorm]:
        lussen, _ = _randen(laag, _bovenkant_plaat(laag))
        kandidaten += _gaten(laag, lussen)
    kandidaten.sort(key=_lusoppervlak, reverse=True)
    gekozen: list[np.ndarray] = []
    for g in kandidaten:
        if any(_binnen(g.mean(0), h) for h in gekozen) or (lagen and _lijn_raakt(vorm, g.mean(0), 2)):
            continue
        gekozen.append(g)
    return [(float(np.ptp(g[:, 0])), float(np.ptp(g[:, 1])), _lusoppervlak(g), _luslengte(g), g.mean(0))
            for g in gekozen]


def afmetingen(vorm: Vorm) -> tuple[float, float, float]:
    """Lengte (langs het element), breedte/dikte (dwars) en hoogte (verticaal) van de omhullende doos."""
    lx, ly, lz = (vorm.max - vorm.min)
    return float(lx), float(ly), float(lz)


# --- vlak meten -------------------------------------------------------------------------------

def _vlakoppervlakken(punten: np.ndarray, driehoeken: np.ndarray) -> dict[tuple, tuple[np.ndarray, float]]:
    """Driehoeken per plat vlak samenvoegen: {(richting, afstand): (normaal, oppervlak m2)}."""
    if len(driehoeken) == 0:
        return {}
    a, b, c = (punten[driehoeken[:, i]] for i in range(3))
    v = np.cross(b - a, c - a) / 2.0
    opp = np.linalg.norm(v, axis=1)
    ok = opp > 1e-9
    n = v[ok] / opp[ok, None]
    d = np.einsum("ij,ij->i", n, a[ok])
    sleutels = np.column_stack([np.round(n, 3), np.round(d, 3)]) + 0.0
    uit: dict[tuple, tuple[np.ndarray, float]] = {}
    for sleutel, normaal, o in zip(map(tuple, sleutels), n, opp[ok]):
        if sleutel in uit:
            uit[sleutel] = (uit[sleutel][0], uit[sleutel][1] + float(o))
        else:
            uit[sleutel] = (normaal, float(o))
    return uit


def vlakken_met_sparingen_terug(lijst: list[Vlak], dieptericting: np.ndarray, sparing_opp: float) -> list[Vlak]:
    """Gat al in de vorm: tel de sparingen weer op bij het grootste vlak aan elke kant (de zijvlakken).

    Alleen de twee grote vlakken dwars op de diepte van het element (bij een wand: de zijvlakken)
    krijgen hun bruto terug; de vlakken die er al stonden zijn netto.
    """
    uit = [v.model_copy() for v in lijst]
    for teken in (1, -1):
        kant = [v for v in uit if teken * float(np.dot(v.normaal, dieptericting)) > RICHTING]
        if kant:
            grootste = max(kant, key=lambda v: v.netto)
            grootste.bruto = grootste.netto + sparing_opp
    return uit


def vlakken(bruto: tuple[np.ndarray, np.ndarray], netto: Optional[tuple[np.ndarray, np.ndarray]] = None,
            minimaal_m2: float = 0.001, maximaal: int = 60) -> list[Vlak]:
    """De platte vlakken van een element met hun oppervlak bruto (zonder sparingen) en netto.

    Voor "vlak meten" in de viewer: Bastiaan (04-12-2026) wil het vlak bruto zien met de sparingen
    apart. Sparingen in het vlak = bruto - netto. Een vlak dat alleen netto bestaat (bijv. een
    dagkant in een sparing) heeft bruto 0. Zonder sparingen is netto gelijk aan bruto.
    """
    b = _vlakoppervlakken(*bruto)
    n = _vlakoppervlakken(*netto) if netto is not None else {k: v for k, v in b.items()}
    uit = []
    for sleutel in set(b) | set(n):
        normaal = (b.get(sleutel) or n[sleutel])[0]
        bo, ne = b.get(sleutel, (None, 0.0))[1], n.get(sleutel, (None, 0.0))[1]
        if max(bo, ne) >= minimaal_m2:
            uit.append(Vlak(normaal=tuple(round(float(x), 6) for x in normaal), bruto=bo, netto=ne))
    uit.sort(key=lambda v: -max(v.bruto, v.netto))
    return uit[:maximaal]


# --- rekenregels: sparingen ---------------------------------------------------------------------

def sparing_maten(element: Vorm, sparing: Vorm, dieptericting: int) -> tuple[float, float, float, float]:
    """Maten van een sparing binnen het element: (breedte, hoogte, oppervlak, volume).

    De sparing wordt afgesneden op de buitenkant van het element: een sparingslichaam dat aan beide
    kanten uitsteekt, telt alleen voor het deel in het element. Volume = oppervlak x diepte in het element.
    """
    lo = np.maximum(element.min, sparing.min)
    hi = np.minimum(element.max, sparing.max)
    maat = np.clip(hi - lo, 0.0, None)
    vlak = [i for i in range(3) if i != dieptericting]
    breedte, hoogte = float(maat[vlak[0]]), float(maat[vlak[1]])
    return breedte, hoogte, breedte * hoogte, breedte * hoogte * float(maat[dieptericting])


def dagkanten(element: Vorm, sparing: Vorm, dieptericting: int, tol: float = 1e-4) -> float:
    """Dagkanten van een sparing in m2: de zijkanten van het gat, over de diepte van het element.

    Een kant telt alleen als die binnen het element ligt. Bij een deur tot op de vloer is er dus
    geen dagkant aan de onderkant; bij een raam wel (bovenkant borstwering).
    """
    lo = np.maximum(element.min, sparing.min)
    hi = np.minimum(element.max, sparing.max)
    maat = np.clip(hi - lo, 0.0, None)
    diepte = float(maat[dieptericting])
    vlak = [i for i in range(3) if i != dieptericting]
    totaal = 0.0
    for as_, andere in ((vlak[0], vlak[1]), (vlak[1], vlak[0])):
        for binnen in (lo[as_] > element.min[as_] + tol, hi[as_] < element.max[as_] - tol):
            if binnen:
                totaal += float(maat[andere]) * diepte
    return totaal


def sparing_al_in_vorm(element: Vorm, sparing: Vorm, dieptericting: int) -> bool:
    """Zit het gat van de sparing al in de vorm? Voor elementen in lagen (geen vorm "met sparing" uit IFC).

    We kijken door het midden van de sparing dwars door het element: raakt die lijn geen enkel vlak
    van het element, dan is daar al een gat.
    """
    lo = np.maximum(element.min, sparing.min)
    hi = np.minimum(element.max, sparing.max)
    if np.any(hi - lo <= 0):
        return False
    return not _lijn_raakt(element, (lo + hi) / 2.0, dieptericting)


def wanddikte_uit_ifc(getekend: float, ifc_dikte: Optional[float], marge: float = 0.10) -> Optional[float]:
    """Wanddikte uit het IFC als de getekende vorm duidelijk dunner is (meer dan 10 %).

    Bastiaan (09-12-2026), voorzetwand: "enkel de afwerkplaat is getekend maar de wand is 60 mm,
    regel + plaat". Dan rekenen we met de dikte uit het IFC (base quantity Width). Geeft None als de
    getekende dikte gewoon klopt.
    """
    if ifc_dikte and ifc_dikte > 0 and getekend < (1.0 - marge) * ifc_dikte:
        return ifc_dikte
    return None


def buitenmaat_kozijn(overall: Optional[float], base_quantity: Optional[float], getekend: float) -> float:
    """Breedte of hoogte van een kozijn in m: de buitenste maat (Bastiaan, 09-12-2026).

    Het IFC geeft twee maten: de kozijnmaat (OverallWidth/OverallHeight) en de base quantity
    (Width/Height). Verschillen die, dan geldt de grootste. Staat geen van beide in het IFC, dan de
    maat van de getekende vorm.
    """
    maten = [x for x in (overall, base_quantity) if x]
    return max(maten) if maten else getekend


def vorm_groter_dan_kozijnmaat(vorm: Vorm, breedte: float, hoogte: float, marge: float = 0.01) -> Optional[str]:
    """Melding als de getekende vorm van een kozijn groter is dan de kozijnmaat (meer dan 1 cm).

    Vaak zit er een waterslag of vensterbank in de vorm. Die telt niet mee in de kozijnmaat: in de
    calculatie is dat een eigen post (Jordi, 10-12-2026, naar eigen inzicht). Wel melden, zodat de
    calculator het ziet.
    """
    lx, _, lz = afmetingen(vorm)
    if lx <= breedte + marge and lz <= hoogte + marge:
        return None
    return (f"De getekende vorm ({_nl(lx)} × {_nl(lz)} m) is groter dan de kozijnmaat ({_nl(breedte)} × "
            f"{_nl(hoogte)} m), vermoedelijk door een waterslag of vensterbank. Die tellen niet mee in de "
            "kozijnmaat; neem ze zo nodig apart op.")


def netto(bruto: float, sparingen: Iterable[float]) -> float:
    """Netto = bruto min de opgegeven sparingen."""
    return bruto - sum(sparingen)


def controle_netto(netto_formule: float, netto_geometrie: float, tolerantie: float = TOLERANTIE_NETTO) -> Optional[str]:
    """Vergelijk netto 'bruto min sparingen' met netto uit de geometrie. Geeft een melding bij verschil."""
    if netto_geometrie <= 0:
        return None
    afwijking = abs(netto_formule - netto_geometrie) / netto_geometrie
    if afwijking <= tolerantie:
        return None
    return (f"Netto volume 'bruto min sparingen' ({_nl(netto_formule)} m³) wijkt {_nl(afwijking * 100, 1)} % af "
            f"van de geometrie met sparingen ({_nl(netto_geometrie)} m³). Controleer de sparingen.")


def _nl(getal: float, decimalen: int = 2) -> str:
    return f"{getal:.{decimalen}f}".replace(".", ",")


# --- base quantities ------------------------------------------------------------------------------

def base_quantities(el: ifcopenshell.entity_instance, schalen: dict[str, float]) -> dict[str, float]:
    """Alle base quantities van een element, omgerekend naar m, m2, m3."""
    uit: dict[str, float] = {}
    for rel in getattr(el, "IsDefinedBy", None) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        definitie = rel.RelatingPropertyDefinition
        if not definitie.is_a("IfcElementQuantity"):
            continue
        for q in definitie.Quantities or []:
            if q.is_a("IfcQuantityLength"):
                uit.setdefault(q.Name, q.LengthValue * schalen["LENGTHUNIT"])
            elif q.is_a("IfcQuantityArea"):
                uit.setdefault(q.Name, q.AreaValue * schalen["AREAUNIT"])
            elif q.is_a("IfcQuantityVolume"):
                uit.setdefault(q.Name, q.VolumeValue * schalen["VOLUMEUNIT"])
            elif q.is_a("IfcQuantityCount"):
                uit.setdefault(q.Name, float(q.CountValue))
    return uit


def vergelijk(waarden: dict[str, float], bq: dict[str, float], koppeling: dict[str, list[str]]) -> list[Vergelijking]:
    """Zet onze maten naast de base quantities uit het IFC, met de afwijking in procenten."""
    uit = []
    for maat, namen in koppeling.items():
        if maat not in waarden:
            continue
        eigen = waarden[maat]
        naam = next((n for n in namen if n in bq), None)
        ifc = bq.get(naam) if naam else None
        afwijking = None if ifc is None or abs(eigen) < 1e-12 else (ifc - eigen) / eigen * 100
        uit.append(Vergelijking(maat=maat, eigen=eigen, ifc_naam=naam, ifc_waarde=ifc, afwijking_procent=afwijking))
    return uit


# --- alles samen ---------------------------------------------------------------------------------

def _instellingen(bruto: bool):
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    s.set("disable-opening-subtractions", bruto)
    return s


def _vormen(f: ifcopenshell.file, producten: list, bruto: bool) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Geometrie van veel elementen tegelijk (parallel): per element-id (punten, driehoeken) in meters.

    De iterator hergebruikt zijn geheugen: we kopiëren de punten en driehoeken direct.
    """
    if not producten:
        return {}
    uit: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    it = ifcopenshell.geom.iterator(_instellingen(bruto), f, max(1, multiprocessing.cpu_count()), include=producten)
    if it.initialize():
        while True:
            shape = it.get()
            geo = shape.geometry
            uit[shape.id] = (np.array(geo.verts, dtype=float).reshape(-1, 3),
                             np.array(geo.faces, dtype=int).reshape(-1, 3))
            if not it.next():
                break
    return uit


def sparingen_zitten_in_vorm(volume_vorm_zonder: float, volume_vorm_met: float,
                             sparingen: list[SparingMaten]) -> bool:
    """Zit het gat van de sparingen al in de vorm van het element zelf?

    Sommige programma's exporteren een wand mét gat (als Brep) én met een losse sparing
    (IfcOpeningElement). Dan is de vorm "zonder sparingen" al netto. Dat herkennen we doordat het
    weglaten van de sparingen de vorm (bijna) niet verandert, terwijl de sparingen wel inhoud hebben.
    """
    inhoud = sum(s.volume for s in sparingen)
    return inhoud > 1e-6 and (volume_vorm_zonder - volume_vorm_met) < 0.05 * inhoud


def _maten_voor(soort: str, b: Vorm, sparingen: list[SparingMaten], el,
                lagen: Optional[list[Vorm]] = None, bq: Optional[dict[str, float]] = None,
                koppeling: Optional[dict[str, list[str]]] = None) -> dict[str, float]:
    """Maten per soort. Sparingen met al_in_vorm: het gat zit al in de vorm, bruto = vorm + die sparingen.

    lagen: de onderdelen van een element in lagen (de omtrek van een vloer is dan die van de grootste laag).
    """
    lx, ly, lz = afmetingen(b)
    in_vorm = [s for s in sparingen if s.al_in_vorm]
    sp_vol = sum(s.volume for s in in_vorm)
    sp_opp = sum(s.oppervlak for s in in_vorm)
    sp_dag = sum(s.dagkanten for s in in_vorm)
    w: dict[str, float] = {}
    if soort == "kozijn":
        schaal = uu.calculate_unit_scale(el.file)
        bq, koppeling = bq or {}, koppeling or {}

        def uit_bq(maat: str) -> Optional[float]:
            return next((bq[n] for n in koppeling.get(maat, []) if n in bq), None)

        ow, oh = getattr(el, "OverallWidth", None), getattr(el, "OverallHeight", None)
        breedte = buitenmaat_kozijn(ow * schaal if ow else None, uit_bq("breedte"), lx)
        hoogte = buitenmaat_kozijn(oh * schaal if oh else None, uit_bq("hoogte"), lz)
        return {"aantal": 1.0, "breedte": breedte, "hoogte": hoogte, "oppervlak": breedte * hoogte,
                "omtrek": 2 * (breedte + hoogte), "volume_bruto": volume(b)}

    vb = volume(b) + sp_vol
    w["volume_bruto"] = vb
    w["volume_netto"] = netto(vb, (s.volume for s in sparingen))
    to = totaal_oppervlak(b) + 2 * sp_opp - sp_dag
    w["totaal_oppervlak_bruto"] = to
    w["totaal_oppervlak_netto"] = to - 2 * sum(s.oppervlak for s in sparingen) + sum(s.dagkanten for s in sparingen)
    if soort == "wand":
        w.update(lengte=lx, hoogte=lz, dikte=ly, bovenvlak=bovenvlak(b))
        zb = zijvlak_per_zijde(b) + sp_opp
        w["zijvlak_bruto_per_zijde"] = zb
        w["zijvlak_netto_per_zijde"] = netto(zb, (s.oppervlak for s in sparingen))
    elif soort == "vloer":
        bv = bovenvlak_plaat(b) + sp_opp
        w.update(lengte=lx, breedte=ly, dikte=dikte_plaat(b), bovenvlak=bv,
                 bovenvlak_netto=netto(bv, (s.oppervlak for s in sparingen)),
                 zijvlak_rondom=zijvlak_rondom(b) - sp_dag,
                 omtrek=max(omtrek_bovenaanzicht(x) for x in lagen) if lagen else omtrek_bovenaanzicht(b))
    elif soort == "kolom":
        w.update(lengte=lx, breedte=ly, hoogte=lz, zijvlak_rondom=zijvlak_rondom(b), bovenvlak=bovenvlak(b))
    elif soort == "balk":
        w.update(lengte=lx, breedte=ly, hoogte=lz, zijvlak_zijkanten=zijvlak_zijkanten(b), bovenvlak=bovenvlak(b))
    else:
        w.update(lengte=lx, breedte=ly, hoogte=lz)
    return w


def meet_model(model: IfcModel, config: Optional[dict] = None) -> dict[str, ElementMaten]:
    """Bereken de maten van alle elementen van een ingelezen model."""
    config = config or laad_config()
    f = model.bestand
    elementen = [model.ifc_element(e.global_id) for e in model.elementen]
    openingen = {r.RelatedOpeningElement for el in elementen for r in (getattr(el, "HasOpenings", None) or [])}
    met_geo = [el for el in elementen if el.Representation is not None]
    bruto_shapes = _vormen(f, met_geo + [o for o in openingen if o.Representation is not None], bruto=True)
    netto_shapes = _vormen(f, [el for el in met_geo if getattr(el, "HasOpenings", None)], bruto=False)
    schalen = {u: uu.calculate_unit_scale(f, u) for u in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")}

    uit: dict[str, ElementMaten] = {}
    for el in elementen:
        uit[el.GlobalId] = _meet_element(el, soort_van(el, config), bruto_shapes, netto_shapes, schalen, config)
    return uit


def _meet_element(el, soort: str, bruto_shapes: dict, netto_shapes: dict, schalen: dict, config: dict) -> ElementMaten:
    m = ElementMaten(global_id=el.GlobalId, soort=soort)
    shape = bruto_shapes.get(el.id())
    gewicht, delen = None, []
    if shape is None:
        delen = [bruto_shapes[o.id()] for o in onderdelen(el) if o.id() in bruto_shapes]
        if delen:
            shape, gewicht = samengevoegde_vorm(delen)
    if shape is None:
        m.waarschuwingen.append("Dit element heeft geen geometrie (of die kon niet gelezen worden); "
                                "er zijn geen maten berekend.")
        return m
    assen = balkassen(el, shape[0]) if soort == "balk" else elementassen(el)
    b = _vorm(shape, assen, gewicht)
    lagen = [_vorm(d, assen) for d in delen] or None
    diepte = 2 if soort == "vloer" else int(np.argmin(b.max - b.min))

    sparing_vormen = []
    for rel in getattr(el, "HasOpenings", None) or []:
        opening = rel.RelatedOpeningElement
        o_shape = bruto_shapes.get(opening.id())
        if o_shape is None:
            m.waarschuwingen.append(f"Sparing '{opening.Name or opening.GlobalId}' heeft geen geometrie.")
            continue
        o = _vorm(o_shape, assen)
        sparing_vormen.append(o)
        breedte, hoogte, opp, vol = sparing_maten(b, o, diepte)
        vulling = next((r.RelatedBuildingElement for r in (opening.HasFillings or [])), None)
        m.sparingen.append(SparingMaten(
            global_id=opening.GlobalId, naam=opening.Name, breedte=breedte, hoogte=hoogte, oppervlak=opp,
            volume=vol, dagkanten=dagkanten(b, o, diepte),
            gevuld_met=vulling.Name if vulling is not None else None))

    n_shape = None if delen else netto_shapes.get(el.id())
    if delen:
        in_vorm = bool(sparing_vormen) and all(sparing_al_in_vorm(b, o, diepte) for o in sparing_vormen)
    else:
        in_vorm = n_shape is not None and sparingen_zitten_in_vorm(volume(b), volume(_vorm(n_shape, assen)),
                                                                   m.sparingen)
    if in_vorm:
        for s in m.sparingen:
            s.al_in_vorm = True
        m.waarschuwingen.append("De sparingen zitten al in de vorm van dit element (zo geëxporteerd). "
                                "Bruto is teruggerekend: vorm + opgegeven sparingen; netto = de vorm.")
    if delen:
        m.waarschuwingen.append(f"Dit element is getekend in {len(delen)} onderdelen (lagen). De maten zijn van "
                                "het element als geheel: de lagen samen.")

    if soort == "vloer":
        dikte = dikte_plaat(b)
        gaten = [g for g in gaten_in_vloer(b, lagen)
                 if not any(np.all(o.min[:2] <= g[4][:2]) and np.all(g[4][:2] <= o.max[:2]) for o in sparing_vormen)]
        for i, (breedte, hoogte, opp, omtrek, _) in enumerate(gaten, 1):
            m.sparingen.append(SparingMaten(
                global_id=f"{el.GlobalId}-gat{i}", naam=f"Gat in de vorm {i}", breedte=breedte, hoogte=hoogte,
                oppervlak=opp, volume=opp * dikte, dagkanten=omtrek * dikte, al_in_vorm=True))
        if gaten:
            m.waarschuwingen.append(f"Deze vloer heeft {len(gaten)} gat(en) in de vorm zelf, zonder losse sparing. "
                                    "Die tellen als sparing: bruto = met het gat dicht; de rand van het gat telt "
                                    "niet mee in de omtrek.")

    koppeling = config.get("base_quantities", {}).get(soort, {})
    bq = base_quantities(el, schalen)
    m.waarden = _maten_voor(soort, b, m.sparingen, el, lagen, bq, koppeling)
    if soort == "kozijn":
        melding = vorm_groter_dan_kozijnmaat(b, m.waarden["breedte"], m.waarden["hoogte"])
        if melding:
            m.waarschuwingen.append(melding)
    if soort == "wand" and el.is_a("IfcWall"):
        _wanddikte_uit_ifc_toepassen(m, bq, koppeling.get("dikte", []))
    m.eenheden = {k: LABELS[k][1] for k in m.waarden}
    m.labels = {k: LABELS[k][0] for k in m.waarden}

    if not delen:
        m.vlakken = vlakken(shape, n_shape)
        sp_opp = sum(s.oppervlak for s in m.sparingen if s.al_in_vorm)
        if sp_opp > 0:
            m.vlakken = vlakken_met_sparingen_terug(m.vlakken, assen[diepte], sp_opp)
    if n_shape is not None and "volume_netto" in m.waarden:
        melding = controle_netto(m.waarden["volume_netto"], volume(_vorm(n_shape, assen)))
        if melding:
            m.waarschuwingen.append(melding)
    m.vergelijking = vergelijk(m.waarden, bq, koppeling)
    return m


def _wanddikte_uit_ifc_toepassen(m: ElementMaten, bq: dict[str, float], namen: list[str]) -> None:
    """Voorzetwand: getekende vorm dunner dan de wanddikte in het IFC -> dikte en volume uit het IFC."""
    w = m.waarden
    ifc = next((bq[n] for n in namen if n in bq), None)
    dikte = wanddikte_uit_ifc(w.get("dikte", 0.0), ifc)
    if dikte is None or "zijvlak_bruto_per_zijde" not in w:
        return
    getekend = w["dikte"]
    w["dikte"] = dikte
    w["volume_bruto"] = w["zijvlak_bruto_per_zijde"] * dikte
    w["volume_netto"] = w["zijvlak_netto_per_zijde"] * dikte
    for s in m.sparingen:
        s.volume = s.oppervlak * dikte
        s.dagkanten = s.dagkanten * dikte / getekend if getekend > 0 else s.dagkanten
    m.waarschuwingen.append(f"Alleen de afwerkplaat is getekend ({getekend * 1000:.0f} mm); de wand is "
                            f"{dikte * 1000:.0f} mm (regelwerk + plaat, wanddikte uit het IFC). Dikte en volume "
                            "rekenen met de wanddikte uit het IFC. Voorzetwand rekenen in m² eenzijdig "
                            "(Bastiaan, 09-12-2026): zie 'Zijvlak bruto, 1 zijde'.")


def som_3d_blok(maten: Iterable[ElementMaten]) -> dict[str, float]:
    """3D-blok: de volumes van de geselecteerde elementen opgeteld (bruto en netto, m3)."""
    lijst = list(maten)
    return {"bruto": sum(m.waarden.get("volume_bruto", 0.0) for m in lijst),
            "netto": sum(m.waarden.get("volume_netto", m.waarden.get("volume_bruto", 0.0)) for m in lijst)}
