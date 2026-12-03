// Modelboom: elementen per verdieping of per IFC-klasse, met zoekveld.

export interface BoomElement {
  global_id: string;
  ifc_klasse: string;
  naam: string | null;
  type_naam: string | null;
  materiaal: string | null;
  verdieping: string | null;
  soort: string;
}

export type Indeling = "verdieping" | "klasse";

export interface Groep {
  naam: string;
  elementen: BoomElement[];
}

const GEEN_VERDIEPING = "(geen verdieping)";

/** Groepeer per verdieping (volgorde zoals in het model, onderste eerst) of per IFC-klasse (alfabetisch). */
export function groepeer(elementen: BoomElement[], indeling: Indeling, verdiepingVolgorde: string[]): Groep[] {
  const groepen = new Map<string, BoomElement[]>();
  for (const e of elementen) {
    const sleutel = indeling === "verdieping" ? e.verdieping ?? GEEN_VERDIEPING : e.ifc_klasse;
    if (!groepen.has(sleutel)) groepen.set(sleutel, []);
    groepen.get(sleutel)!.push(e);
  }
  const namen = [...groepen.keys()];
  if (indeling === "verdieping") {
    const plek = (n: string) => (n === GEEN_VERDIEPING ? Infinity : verdiepingVolgorde.indexOf(n) === -1 ? 1e9 : verdiepingVolgorde.indexOf(n));
    namen.sort((a, b) => plek(a) - plek(b) || a.localeCompare(b, "nl"));
  } else {
    namen.sort((a, b) => a.localeCompare(b, "nl"));
  }
  return namen.map((naam) => ({
    naam,
    elementen: groepen.get(naam)!.slice().sort((a, b) => (a.naam ?? "").localeCompare(b.naam ?? "", "nl")),
  }));
}

/** Zoek in naam, type, IFC-klasse, materiaal en GlobalId (hoofdletters maken niet uit). */
export function filter(elementen: BoomElement[], zoekterm: string): BoomElement[] {
  const z = zoekterm.trim().toLowerCase();
  if (!z) return elementen;
  return elementen.filter((e) =>
    [e.naam, e.type_naam, e.ifc_klasse, e.materiaal, e.global_id].some((v) => v && v.toLowerCase().includes(z)),
  );
}
