// Opmaak van getallen en eenheden, en kleine rekenfuncties voor de metingen in de viewer.

export type Punt = [number, number, number];

const formatters = new Map<number, Intl.NumberFormat>();

/** 9 -> "9,00"; 1234.5 -> "1.234,50". Geen waarde -> "–". */
export function getal(waarde: number | null | undefined, decimalen = 2): string {
  if (waarde === null || waarde === undefined || Number.isNaN(waarde)) return "–";
  let f = formatters.get(decimalen);
  if (!f) {
    f = new Intl.NumberFormat("nl-NL", { minimumFractionDigits: decimalen, maximumFractionDigits: decimalen });
    formatters.set(decimalen, f);
  }
  return f.format(waarde);
}

/** Eenheid zoals een calculator die leest: m2 -> m², m3 -> m³. */
export function eenheidTekst(eenheid: string | null | undefined): string {
  return ({ m2: "m²", m3: "m³" } as Record<string, string>)[eenheid ?? ""] ?? eenheid ?? "";
}

export function metEenheid(waarde: number | null | undefined, eenheid: string, decimalen = 2): string {
  return `${getal(waarde, decimalen)} ${eenheidTekst(eenheid)}`.trim();
}

/**
 * Oppervlak van een vlakke veelhoek in de ruimte (m²), ook als die schuin staat.
 * Methode van Newell: tel per zijde het kruisproduct op; de helft van de lengte is het oppervlak.
 */
export function oppervlakPolygoon(punten: Punt[]): number {
  if (punten.length < 3) return 0;
  let nx = 0, ny = 0, nz = 0;
  for (let i = 0; i < punten.length; i++) {
    const [x1, y1, z1] = punten[i];
    const [x2, y2, z2] = punten[(i + 1) % punten.length];
    nx += (y1 - y2) * (z1 + z2);
    ny += (z1 - z2) * (x1 + x2);
    nz += (x1 - x2) * (y1 + y2);
  }
  return Math.hypot(nx, ny, nz) / 2;
}

/** Lengte van een gebroken lijn (m). */
export function lengtePolylijn(punten: Punt[]): number {
  let totaal = 0;
  for (let i = 1; i < punten.length; i++) {
    const [a, b] = [punten[i - 1], punten[i]];
    totaal += Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  }
  return totaal;
}
