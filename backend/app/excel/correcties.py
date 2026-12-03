"""Correcties op de uittrekstaat-template.

Het template in referentie/ wordt nooit gewijzigd. Fouten die erin zitten (afwijkende formules,
een verkeerd totaalbereik, een ontbrekende eenheid) staan als lijst `correcties:` in
config/excel_mapping.yaml. Per correctie:

    tabblad  tabblad, bijv. '§21'
    cel      één cel ('G217') of een bereik in één kolom ('J61:J74')
    was      wat er nu in het template staat (null = lege cel); bij een bereik met {r} voor het rijnummer
    wordt    wat er moet staan (null = cel leegmaken); ook met {r}
    reden    uitleg in gewone taal

Staat er iets anders in het template dan `was`, dan is het template intussen veranderd (misschien
heeft Bastiaan het zelf al hersteld). Dan stopt het programma met een duidelijke melding in plaats
van iets te overschrijven.
"""
from __future__ import annotations

import re

_BEREIK = re.compile(r"^([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?$")


def correctie_cellen(mapping: dict) -> list[dict]:
    """Schrijf alle correcties uit naar losse cellen: [{tabblad, cel, was, wordt, reden}, ...]."""
    from backend.app.excel.calculatieregels import MappingFout

    uit: list[dict] = []
    for c in mapping.get("correcties") or []:
        m = _BEREIK.match(str(c["cel"]))
        if not m or (m.group(3) and m.group(3) != m.group(1)):
            raise MappingFout(f"Correctie {c['tabblad']}!{c['cel']}: alleen één cel of een bereik in één kolom.")
        kolom, van = m.group(1), int(m.group(2))
        tot = int(m.group(4)) if m.group(4) else van
        for rij in range(van, tot + 1):
            vul = (lambda w, r=rij: None if w is None else str(w).replace("{r}", str(r)))
            uit.append({"tabblad": c["tabblad"], "cel": f"{kolom}{rij}", "was": vul(c.get("was")),
                        "wordt": vul(c.get("wordt")), "reden": c.get("reden", "")})
    return uit


def _gelijk(huidig, was) -> bool:
    if huidig is None or (isinstance(huidig, str) and not huidig.strip()):
        return was is None
    return was is not None and str(huidig).strip() == str(was).strip()


def controleer_en_geef(mapping: dict, waarde_van) -> dict[tuple[str, str], object]:
    """Controleer elke correctie tegen het template en geef {(tabblad, cel): nieuwe waarde}.

    `waarde_van(tabblad, cel)` levert de huidige waarde in het template.
    """
    from backend.app.excel.calculatieregels import MappingFout

    nieuw: dict[tuple[str, str], object] = {}
    for c in correctie_cellen(mapping):
        huidig = waarde_van(c["tabblad"], c["cel"])
        if not _gelijk(huidig, c["was"]):
            raise MappingFout(
                f"Correctie {c['tabblad']}!{c['cel']}: het template bevat '{huidig}', verwacht '{c['was']}'. "
                f"Is het template gewijzigd (of al hersteld)? Pas 'correcties' in config/excel_mapping.yaml aan.")
        nieuw[(c["tabblad"], c["cel"])] = c["wordt"]
    return nieuw


def pas_correcties_toe(werkboek, mapping: dict) -> None:
    """Voer de correcties uit op een geopend (niet read-only) openpyxl-werkboek.

    Alleen bedoeld voor een kopie (de export); het origineel in referentie/ wordt nooit opgeslagen.
    """
    nieuw = controleer_en_geef(mapping, lambda tab, cel: werkboek[tab][cel].value)
    for (tab, cel), waarde in nieuw.items():
        werkboek[tab][cel].value = waarde
