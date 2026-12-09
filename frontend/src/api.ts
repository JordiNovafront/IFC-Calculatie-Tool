// Verbinding met de lokale backend (dezelfde computer).
import type { BoomElement } from "./modelboom";
import type { Vlak } from "./vlak";

export interface VerdiepingInfo { global_id: string; naam: string | null; hoogte: number | null; aantal_elementen: number }
export interface ElementVerwijzing { global_id: string; ifc_klasse: string; naam: string | null }
export interface Importrapport {
  bestand: string; schema_naam: string; lengte_eenheid: string; aantal_elementen: number; aantal_onderdelen?: number;
  per_klasse: Record<string, number>; verdiepingen: VerdiepingInfo[];
  zonder_geometrie: ElementVerwijzing[]; zonder_materiaal: ElementVerwijzing[]; zonder_verdieping: ElementVerwijzing[];
  vorm_in_onderdelen: ElementVerwijzing[];
}
export interface SparingMaten {
  global_id: string; naam: string | null; breedte: number; hoogte: number; oppervlak: number; volume: number;
  dagkanten: number; gevuld_met: string | null;
  al_in_vorm?: boolean;
}
export interface Vergelijking { maat: string; eigen: number; ifc_naam: string | null; ifc_waarde: number | null; afwijking_procent: number | null }
export interface ElementMaten {
  global_id: string; soort: string; waarden: Record<string, number>; eenheden: Record<string, string>;
  labels: Record<string, string>; sparingen: SparingMaten[]; vergelijking: Vergelijking[]; waarschuwingen: string[];
  vlakken: Vlak[];
}
export interface ElementDetail {
  element: Omit<BoomElement, "soort">; maten: ElementMaten; eigenschappen: Record<string, Record<string, unknown>>;
}
export interface UploadAntwoord { model_id: string; bestandsnaam: string; rapport: Importrapport }

/** Online demo (GitHub Pages): geen server, alleen het testmodel met vooraf berekende waarden. */
export const DEMO = import.meta.env.MODE === "demo";
export const DEMO_IFC = "demo/testmodel_ifc4.ifc";

interface DemoData { upload: UploadAntwoord; elementen: BoomElement[]; details: Record<string, ElementDetail> }
let demoData: Promise<DemoData> | null = null;
function demo(): Promise<DemoData> {
  demoData ??= fetch("demo/testmodel.json").then((r) => json<DemoData>(r));
  return demoData;
}

/** 3D-blok: volumes van de gekozen elementen opgeteld (zelfde regel als de backend, som_3d_blok). */
export function som3dBlok(maten: ElementMaten[]): { bruto: number; netto: number; aantal: number } {
  return {
    bruto: maten.reduce((t, m) => t + (m.waarden.volume_bruto ?? 0), 0),
    netto: maten.reduce((t, m) => t + (m.waarden.volume_netto ?? m.waarden.volume_bruto ?? 0), 0),
    aantal: maten.length,
  };
}

async function json<T>(antwoord: Response): Promise<T> {
  if (!antwoord.ok) {
    let melding = `Fout ${antwoord.status}`;
    try { melding = (await antwoord.json()).detail ?? melding; } catch { /* geen JSON */ }
    throw new Error(melding);
  }
  return antwoord.json() as Promise<T>;
}

export async function upload(bestand: File): Promise<UploadAntwoord> {
  if (DEMO) {
    if (bestand.name !== "testmodel_ifc4.ifc") {
      throw new Error("De online demo werkt alleen met het testmodel. Eigen IFC-bestanden openen kan in de lokale tool (start.bat).");
    }
    return (await demo()).upload;
  }
  return json(await fetch(`api/modellen?bestandsnaam=${encodeURIComponent(bestand.name)}`, {
    method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: bestand,
  }));
}

export async function elementen(modelId: string): Promise<BoomElement[]> {
  if (DEMO) return (await demo()).elementen;
  return json(await fetch(`api/modellen/${modelId}/elementen`));
}

export async function element(modelId: string, globalId: string): Promise<ElementDetail> {
  if (DEMO) {
    const d = (await demo()).details[globalId];
    if (!d) throw new Error(`Element '${globalId}' niet gevonden in dit model.`);
    return d;
  }
  return json(await fetch(`api/modellen/${modelId}/elementen/${encodeURIComponent(globalId)}`));
}

export async function blok3d(modelId: string, globalIds: string[]): Promise<{ bruto: number; netto: number; aantal: number }> {
  if (DEMO) {
    const { details } = await demo();
    return som3dBlok(globalIds.filter((g) => details[g]).map((g) => details[g].maten));
  }
  return json(await fetch(`api/modellen/${modelId}/3d-blok`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ global_ids: globalIds }),
  }));
}
