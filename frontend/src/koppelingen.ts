// Koppelingen element ↔ calculatieregel: losse functies voor het paneel Koppelingen en de modelboom.
import type { BoomElement } from "./modelboom";

export interface Hoeveelheid { naam: string; kolom: string; eenheid: string | null }
export interface Calculatieregel { id: string; hoofdstuk: string; titel: string; hoeveelheden: Hoeveelheid[] }
export interface MeetwijzeInfo { naam: string; eenheid: string; omschrijving: string }
export interface Koppeling {
  global_id: string; calculatieregel_id: string;
  /** Kolom van de hoeveelheid; null = de hoofdhoeveelheid (eerste kolom) van de regel. */
  hoeveelheidskolom: string | null;
  meetwijze: string | null; meegenomen: boolean; reden_uitgesloten: string | null; bron: string;
}
export type Koppelstatus = "automatisch" | "handmatig" | "niet gekoppeld";
export interface KoppelOverzicht {
  status: Record<string, Koppelstatus>; koppelingen: Koppeling[]; meldingen: string[];
  /** Elementen met handmatige koppelingen (ook als de calculator alles heeft weggehaald). */
  handmatig?: string[];
}

/** Zoek calculatieregels op id (begin) of titel (deel); id-treffers eerst. Lege zoekterm = niets. */
export function zoekRegels(regels: Calculatieregel[], zoekterm: string, max = 30): Calculatieregel[] {
  const z = zoekterm.trim().toLowerCase();
  if (!z) return [];
  const opId = regels.filter((r) => r.id.toLowerCase().startsWith(z));
  const opTitel = regels.filter((r) => !opId.includes(r) && r.titel.toLowerCase().includes(z));
  return [...opId, ...opTitel].slice(0, max);
}

/** Meetwijzen die dezelfde eenheid geven als de hoeveelheid; eenheid onbekend (template) = alle. */
export function meetwijzenVoor(meetwijzen: MeetwijzeInfo[], eenheid: string | null): MeetwijzeInfo[] {
  return eenheid ? meetwijzen.filter((m) => m.eenheid === eenheid) : meetwijzen;
}

/** Voorgestelde meetwijze: de eerste die past bij de eenheid (null als er geen past). */
export function stelMeetwijzeVoor(meetwijzen: MeetwijzeInfo[], eenheid: string | null): string | null {
  return meetwijzenVoor(meetwijzen, eenheid)[0]?.naam ?? null;
}

/** De hoeveelheid van een regel bij een kolom; null = hoofdhoeveelheid. */
export function hoeveelheidVan(regel: Calculatieregel, kolom: string | null): Hoeveelheid | null {
  return (kolom === null ? regel.hoeveelheden[0] : regel.hoeveelheden.find((h) => h.kolom === kolom)) ?? null;
}

/** Filter "Niet gekoppeld": elementen (geen onderdelen) zonder koppeling. */
export function alleenNietGekoppeld(elementen: BoomElement[], status: Record<string, Koppelstatus>): BoomElement[] {
  return elementen.filter((e) => !e.onderdeel_van && (status[e.global_id] ?? "niet gekoppeld") === "niet gekoppeld");
}

export function telStatus(status: Record<string, Koppelstatus>): Record<Koppelstatus, number> {
  const uit: Record<Koppelstatus, number> = { automatisch: 0, handmatig: 0, "niet gekoppeld": 0 };
  for (const s of Object.values(status)) uit[s] += 1;
  return uit;
}

/** De selectie uitgebreid met alle elementen met dezelfde typenaam (onderdelen niet). */
export function zelfdeType(elementen: BoomElement[], guids: string[]): string[] {
  const types = new Set(elementen.filter((e) => guids.includes(e.global_id) && e.type_naam).map((e) => e.type_naam));
  const erbij = elementen.filter((e) => !e.onderdeel_van && e.type_naam && types.has(e.type_naam)).map((e) => e.global_id);
  return [...new Set([...guids, ...erbij])];
}

export interface SelectieKoppeling {
  calculatieregel_id: string; hoeveelheidskolom: string | null; meetwijze: string | null;
  /** Aantal geselecteerde elementen met deze koppeling. */
  aantal: number; bronnen: string[];
}

/** Koppelingen van de geselecteerde elementen, samengevat per (regel, hoeveelheid, meetwijze). */
export function koppelingenVanSelectie(koppelingen: Koppeling[], guids: string[]): SelectieKoppeling[] {
  const gekozen = new Set(guids);
  const groepen = new Map<string, SelectieKoppeling & { elementen: Set<string> }>();
  for (const k of koppelingen) {
    if (!gekozen.has(k.global_id)) continue;
    const sleutel = JSON.stringify([k.calculatieregel_id, k.hoeveelheidskolom, k.meetwijze]);
    let g = groepen.get(sleutel);
    if (!g) {
      g = { calculatieregel_id: k.calculatieregel_id, hoeveelheidskolom: k.hoeveelheidskolom, meetwijze: k.meetwijze,
        aantal: 0, bronnen: [], elementen: new Set() };
      groepen.set(sleutel, g);
    }
    g.elementen.add(k.global_id);
    if (!g.bronnen.includes(k.bron)) g.bronnen.push(k.bron);
  }
  return [...groepen.values()].map(({ elementen, ...r }) => ({ ...r, aantal: elementen.size, bronnen: r.bronnen.sort() }));
}
