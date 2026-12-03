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

/**
 * Oppervlak van een vlak dat uit driehoeken bestaat (m²): de som van de driehoeken.
 * Zo telt een gat in het vlak (bijv. een sparing) vanzelf niet mee.
 * `punten` = x,y,z achter elkaar; zonder `indices` vormen elke drie punten een driehoek.
 */
export function oppervlakDriehoeken(punten: ArrayLike<number>, indices?: ArrayLike<number>): number {
  const n = indices ? indices.length : punten.length / 3;
  const idx = (k: number) => (indices ? indices[k] : k);
  let totaal = 0;
  for (let k = 0; k + 2 < n; k += 3) {
    const [a, b, c] = [idx(k), idx(k + 1), idx(k + 2)].map((i) => [punten[3 * i], punten[3 * i + 1], punten[3 * i + 2]]);
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    totaal += Math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]) / 2;
  }
  return totaal;
}
