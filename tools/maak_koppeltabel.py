"""Startversie van de koppeltabel config/stabu_koppeling.xlsx maken (eenmalig) of het tabblad Meetwijzen bijwerken.

    .venv/bin/python tools/maak_koppeltabel.py               # nieuwe koppeltabel (weigert als hij al bestaat)
    .venv/bin/python tools/maak_koppeltabel.py --overschrijf # opnieuw maken: wist de rijen van Bastiaan!
    .venv/bin/python tools/maak_koppeltabel.py --meetwijzen  # alleen tabblad Meetwijzen bijwerken, rijen blijven

Daarna beheert Bastiaan de koppeltabel zelf. De startversie bevat alleen rijen voor het testmodel.
De opbouw (tabblad, kolomnamen) komt uit config/excel_mapping.yaml.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.koppelen import MEETWIJZEN, koppeltabel_instellingen  # noqa: E402

MAPPING = ROOT / "config" / "excel_mapping.yaml"

# Startregels voor het testmodel (plan fase 2, akkoord 10-12-2026). Bastiaan vult de echte regels aan.
START = [
    dict(ifc_klasse="IfcWall", materiaal_bevat="beton", calculatieregel="21.05", hoeveelheid="tot. M2",
         meetwijze="zijvlak_bruto_2_zijden", opmerking="Bekisting wand, 2 zijden"),
    dict(ifc_klasse="IfcWall", materiaal_bevat="beton", calculatieregel="21.05", hoeveelheid="beton",
         meetwijze="volume_netto", opmerking="Beton wand"),
    dict(ifc_klasse="IfcWall", materiaal_bevat="beton", calculatieregel="21.05", hoeveelheid="tot. Wap.",
         meetwijze="wapening_via_kengetal", opmerking="Wapening wand (kengetal in fase 4)"),
    dict(ifc_klasse="IfcColumn", materiaal_bevat="beton", calculatieregel="21.05", hoeveelheid="beton",
         meetwijze="volume_netto", opmerking="Beton kolom"),
    dict(ifc_klasse="IfcSlab", materiaal_bevat="beton", calculatieregel="21.08", hoeveelheid="tot.",
         meetwijze="bovenvlak", opmerking="Betonvloer m2"),
    dict(ifc_klasse="IfcSlab", materiaal_bevat="beton", calculatieregel="21.08", hoeveelheid="beton",
         meetwijze="volume_netto", opmerking="Beton vloer"),
    dict(ifc_klasse="IfcSlab", materiaal_bevat="beton", calculatieregel="21.08", hoeveelheid="tot. Wap.",
         meetwijze="wapening_via_kengetal", opmerking="Wapening vloer (kengetal in fase 4)"),
    dict(ifc_klasse="IfcWall", materiaal_bevat="kalkzandsteen", calculatieregel="22.03", hoeveelheid="tot.",
         meetwijze="zijvlak_bruto_per_zijde", opmerking="Lijmwerk kalkzandsteen, 1 zijde"),
    dict(ifc_klasse="IfcWindow, IfcDoor", materiaal_bevat="hout", calculatieregel="30.04", hoeveelheid="tot.",
         meetwijze="oppervlak", opmerking="Houten buitenkozijn m2 (buitenmaat)"),
    dict(ifc_klasse="IfcWindow, IfcDoor", materiaal_bevat="hout", calculatieregel="30.04", hoeveelheid="aantal",
         meetwijze="aantal", opmerking="Houten buitenkozijn stuks"),
]

KOP = Font(bold=True, color="FFFFFF")
KOPVULLING = PatternFill("solid", fgColor="1F4E78")


def _meetwijzen_blad(wb, naam: str):
    if naam in wb.sheetnames:
        del wb[naam]
    ws = wb.create_sheet(naam)
    ws.append(["Meetwijze", "Eenheid", "Omschrijving"])
    for m in MEETWIJZEN.values():
        ws.append([m.naam, m.eenheid, m.omschrijving])
    for c in ws[1]:
        c.font, c.fill = KOP, KOPVULLING
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 28, 9, 70
    ws.freeze_panes = "A2"
    return ws


def maak(pad: Path) -> None:
    inst = koppeltabel_instellingen(MAPPING)
    kolommen = inst["kolommen"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = inst["tabblad"]
    velden = list(kolommen)
    ws.append([kolommen[v] for v in velden])
    for rij in START:
        ws.append([rij.get(v) for v in velden])
    for c in ws[1]:
        c.font, c.fill = KOP, KOPVULLING
    for letter, breedte in zip("ABCDEFGH", (20, 16, 16, 16, 15, 12, 26, 40)):
        ws.column_dimensions[letter].width = breedte
    ws.freeze_panes = "A2"
    for c in ws[f"{openpyxl.utils.get_column_letter(velden.index('calculatieregel') + 1)}"]:
        c.number_format = "@"  # als tekst: 21.10 blijft 21.10
    _meetwijzen_blad(wb, inst["meetwijzen_tabblad"])
    keuze = DataValidation(type="list", formula1=f"='{inst['meetwijzen_tabblad']}'!$A$2:$A${len(MEETWIJZEN) + 1}",
                           allow_blank=True)
    ws.add_data_validation(keuze)
    keuze.add(f"{openpyxl.utils.get_column_letter(velden.index('meetwijze') + 1)}2:"
              f"{openpyxl.utils.get_column_letter(velden.index('meetwijze') + 1)}1000")
    wb.save(pad)


def werk_meetwijzen_bij(pad: Path) -> None:
    inst = koppeltabel_instellingen(MAPPING)
    wb = openpyxl.load_workbook(pad)
    _meetwijzen_blad(wb, inst["meetwijzen_tabblad"])
    wb.save(pad)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uitvoer", type=Path, default=ROOT / "config" / "stabu_koppeling.xlsx")
    ap.add_argument("--overschrijf", action="store_true")
    ap.add_argument("--meetwijzen", action="store_true")
    a = ap.parse_args()
    if a.meetwijzen:
        werk_meetwijzen_bij(a.uitvoer)
        print(f"Tabblad Meetwijzen bijgewerkt: {a.uitvoer}")
        return
    if a.uitvoer.exists() and not a.overschrijf:
        sys.exit(f"{a.uitvoer} bestaat al (beheer Bastiaan). Gebruik --meetwijzen of --overschrijf.")
    maak(a.uitvoer)
    print(f"Geschreven: {a.uitvoer}")


if __name__ == "__main__":
    main()
