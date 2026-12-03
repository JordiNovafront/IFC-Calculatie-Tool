// Verbinding met de lokale backend (dezelfde computer).
import type { BoomElement } from "./modelboom";

export interface VerdiepingInfo { global_id: string; naam: string | null; hoogte: number | null; aantal_elementen: number }
export interface ElementVerwijzing { global_id: string; ifc_klasse: string; naam: string | null }
export interface Importrapport {
  bestand: string; schema_naam: string; lengte_eenheid: string; aantal_elementen: number;
  per_klasse: Record<string, number>; verdiepingen: VerdiepingInfo[];
  zonder_geometrie: ElementVerwijzing[]; zonder_materiaal: ElementVerwijzing[]; zonder_verdieping: ElementVerwijzing[];
}
export interface SparingMaten {
  global_id: string; naam: string | null; breedte: number; hoogte: number; oppervlak: number; volume: number;
  dagkanten: number; gevuld_met: string | null;
}
export interface Vergelijking { maat: string; eigen: number; ifc_naam: string | null; ifc_waarde: number | null; afwijking_procent: number | null }
export interface ElementMaten {
  global_id: string; soort: string; waarden: Record<string, number>; eenheden: Record<string, string>;
  labels: Record<string, string>; sparingen: SparingMaten[]; vergelijking: Vergelijking[]; waarschuwingen: string[];
}
export interface ElementDetail {
  element: Omit<BoomElement, "soort">; maten: ElementMaten; eigenschappen: Record<string, Record<string, unknown>>;
}
export interface UploadAntwoord { model_id: string; bestandsnaam: string; rapport: Importrapport }

async function json<T>(antwoord: Response): Promise<T> {
  if (!antwoord.ok) {
    let melding = `Fout ${antwoord.status}`;
    try { melding = (await antwoord.json()).detail ?? melding; } catch { /* geen JSON */ }
    throw new Error(melding);
  }
  return antwoord.json() as Promise<T>;
}

export async function upload(bestand: File): Promise<UploadAntwoord> {
  return json(await fetch(`api/modellen?bestandsnaam=${encodeURIComponent(bestand.name)}`, {
    method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: bestand,
  }));
}

export async function elementen(modelId: string): Promise<BoomElement[]> {
  return json(await fetch(`api/modellen/${modelId}/elementen`));
}

export async function element(modelId: string, globalId: string): Promise<ElementDetail> {
  return json(await fetch(`api/modellen/${modelId}/elementen/${encodeURIComponent(globalId)}`));
}

export async function blok3d(modelId: string, globalIds: string[]): Promise<{ bruto: number; netto: number; aantal: number }> {
  return json(await fetch(`api/modellen/${modelId}/3d-blok`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ global_ids: globalIds }),
  }));
}
