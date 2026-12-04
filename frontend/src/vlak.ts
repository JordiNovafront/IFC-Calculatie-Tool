// Vlak meten: het aangeklikte vlak opzoeken in de vlakken die de backend per element berekent
// (bruto zonder sparingen, netto met sparingen). Bastiaan (04-12-2026): sparingen apart tonen.
import type { Punt } from "./opmaak";

export interface Vlak { normaal: Punt; bruto: number; netto: number }

/** Richting van three.js (y omhoog) naar IFC (z omhoog). */
export function naarIfcRichting([x, y, z]: Punt): Punt {
  return [x, -z, y];
}

/**
 * Zoek het vlak met dezelfde richting (ook omgekeerd) waarvan het netto-oppervlak past bij wat de
 * viewer zelf heeft gemeten. Past er niets (verschil > 2 %, minstens 0,01 m²), dan null.
 */
export function zoekVlak(vlakken: Vlak[], normaalIfc: Punt, nettoGemeten: number): Vlak | null {
  const lengte = Math.hypot(...normaalIfc) || 1;
  const n = normaalIfc.map((c) => c / lengte);
  let beste: Vlak | null = null;
  let verschil = Infinity;
  for (const v of vlakken) {
    const dot = v.normaal[0] * n[0] + v.normaal[1] * n[1] + v.normaal[2] * n[2];
    if (Math.abs(dot) < 0.999 || v.netto <= 0) continue;
    const d = Math.abs(v.netto - nettoGemeten);
    if (d < verschil) { beste = v; verschil = d; }
  }
  return beste && verschil <= Math.max(0.01, 0.02 * nettoGemeten) ? beste : null;
}
