// Panelen: eigenschappen van een element, 3D-blok, importrapport, versievergelijking en koppelingen.
import type { ElementDetail, Importrapport, Versievergelijking } from "./api";
import {
  hoeveelheidVan, koppelingenVanSelectie, meetwijzenVoor, stelMeetwijzeVoor, telStatus,
  type Calculatieregel, type KoppelOverzicht, type Koppelstatus, type MeetwijzeInfo,
} from "./koppelingen";
import { eenheidTekst, getal, metEenheid } from "./opmaak";

const esc = (t: unknown) =>
  String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

function waardeTekst(w: unknown): string {
  if (w === null || w === undefined || w === "") return "–";
  if (typeof w === "number") return Number.isInteger(w) ? String(w) : getal(w, 3);
  if (typeof w === "boolean") return w ? "ja" : "nee";
  if (Array.isArray(w)) return w.map(waardeTekst).join(", ");
  return String(w);
}

export function eigenschappenHtml(d: ElementDetail): string {
  const { element: e, maten: m } = d;
  const maten = Object.keys(m.waarden).map((k) => `
    <tr data-testid="maat-${esc(k)}"><td>${esc(m.labels[k] ?? k)}</td>
      <td class="getal">${esc(metEenheid(m.waarden[k], m.eenheden[k] ?? "", k === "aantal" ? 0 : 2))}</td></tr>`).join("");
  const sparingen = m.sparingen.length ? `
    <h3>Opgegeven sparingen</h3>
    <table data-testid="sparingen"><tr><th>Sparing</th><th>b × h</th><th>Opp. / volume</th><th>Dagkanten</th></tr>
    ${m.sparingen.map((s) => `<tr><td>${esc(s.naam ?? s.global_id)}${s.gevuld_met ? `<div class="klein">gevuld met: ${esc(s.gevuld_met)}</div>` : ""}${s.al_in_vorm ? `<div class="klein">gat zit al in de vorm</div>` : ""}</td>
      <td class="getal">${getal(s.breedte)} ×<br>${getal(s.hoogte)} m</td><td class="getal">${metEenheid(s.oppervlak, "m2")}<div class="klein">${metEenheid(s.volume, "m3", 3)}</div></td><td class="getal">${metEenheid(s.dagkanten, "m2")}</td></tr>`).join("")}
    </table>` : "";
  const vergelijking = m.vergelijking.length ? `
    <h3>Controle met base quantities uit het IFC</h3>
    <table data-testid="vergelijking"><tr><th>Maat</th><th>Tool</th><th>IFC</th><th>Verschil</th></tr>
    ${m.vergelijking.map((v) => {
      const afw = v.afwijking_procent;
      const cls = afw !== null && Math.abs(afw) > 1 ? "afwijking" : "";
      return `<tr><td>${esc(m.labels[v.maat] ?? v.maat)}<div class="klein">${esc(v.ifc_naam ?? "niet in IFC")}</div></td>
        <td class="getal">${getal(v.eigen, 3)}</td><td class="getal">${getal(v.ifc_waarde, 3)}</td>
        <td class="getal ${cls}">${afw === null ? "–" : `${afw > 0 ? "+" : ""}${getal(afw, 1)} %`}</td></tr>`;
    }).join("")}
    </table>` : "";
  const psets = Object.entries(d.eigenschappen).map(([naam, props]) => `
    <details class="pset"><summary>${esc(naam)}</summary><table>
      ${Object.entries(props).map(([k, w]) => `<tr><td>${esc(k)}</td><td>${esc(waardeTekst(w))}</td></tr>`).join("")}
    </table></details>`).join("");
  return `
    <h2>${esc(e.naam ?? "(geen naam)")}</h2>
    <div class="klein">${esc(e.ifc_klasse)} · <code>${esc(e.global_id)}</code></div>
    <dl class="kenmerken">
      <dt>Type</dt><dd>${esc(e.type_naam ?? "–")}</dd>
      <dt>Materiaal</dt><dd>${esc(e.materiaal ?? "– (niet ingevuld)")}</dd>
      <dt>Verdieping</dt><dd>${esc(e.verdieping ?? "– (niet ingevuld)")}</dd>
      <dt>Soort</dt><dd>${esc(m.soort)}</dd>
    </dl>
    ${m.waarschuwingen.map((w) => `<div class="waarsch">${esc(w)}</div>`).join("")}
    <h3>Maten (voorlopig bruto; netto = bruto − opgegeven sparingen)</h3>
    <table>${maten || `<tr><td class="leeg">Geen maten beschikbaar.</td></tr>`}</table>
    ${sparingen}${vergelijking}
    <h3>Eigenschappen (alle property sets)</h3>${psets || `<p class="leeg">Geen property sets.</p>`}`;
}

export function blokHtml(b: { bruto: number; netto: number; aantal: number }): string {
  return `<h3>3D-blok (selectie)</h3>
    <div>${b.aantal} elementen</div>
    <table><tr><td>Volume bruto</td><td class="getal blok-getal">${metEenheid(b.bruto, "m3")}</td></tr>
    <tr><td>Volume netto</td><td class="getal blok-getal">${metEenheid(b.netto, "m3")}</td></tr></table>
    <p class="klein">Netto = bruto − opgegeven sparingen. Ctrl+klik om elementen toe te voegen of weg te halen.</p>`;
}

function lijstElementen(titel: string, lijst: { global_id: string; ifc_klasse: string; naam: string | null }[], leeg: string) {
  if (!lijst.length) return `<h3>${esc(titel)}</h3><p class="leeg">${esc(leeg)}</p>`;
  return `<h3>${esc(titel)} (${lijst.length})</h3><div class="waarsch"><ul>${lijst
    .map((e) => `<li>${esc(e.naam ?? "(geen naam)")} <span class="klein">${esc(e.ifc_klasse)} · ${esc(e.global_id)}</span></li>`)
    .join("")}</ul></div>`;
}

export function rapportHtml(r: Importrapport): string {
  const klassen = Object.entries(r.per_klasse).sort(([a], [b]) => a.localeCompare(b));
  return `
    <h2>Importrapport</h2>
    <dl class="kenmerken">
      <dt>Bestand</dt><dd>${esc(r.bestand)}</dd><dt>Schema</dt><dd>${esc(r.schema_naam)}</dd>
      <dt>Eenheid</dt><dd>${esc(r.lengte_eenheid)}</dd><dt>Elementen</dt><dd>${r.aantal_elementen}</dd>${r.aantal_onderdelen ? `<dt>Onderdelen</dt><dd data-testid="aantal-onderdelen">${r.aantal_onderdelen} (lagen; tellen niet los)</dd>` : ""}
    </dl>
    <h3>Per IFC-klasse</h3>
    <table>${klassen.map(([k, n]) => `<tr data-testid="klasse-${esc(k)}"><td>${esc(k)}</td><td class="getal">${n}</td></tr>`).join("")}</table>
    <h3>Verdiepingen</h3>
    <table><tr><th>Verdieping</th><th>Peil</th><th>Elementen</th></tr>
    ${r.verdiepingen.map((v) => `<tr><td>${esc(v.naam ?? "(geen naam)")}</td><td class="getal">${v.hoogte === null ? "–" : `${getal(v.hoogte, 3)} m`}</td><td class="getal">${v.aantal_elementen}</td></tr>`).join("")}
    </table>
    ${lijstElementen("Elementen zonder geometrie", r.zonder_geometrie, "Geen elementen zonder geometrie.")}
    ${(r.vorm_in_onderdelen ?? []).length ? lijstElementen("Element in lagen (telt als 1 element; maten van de lagen samen)", r.vorm_in_onderdelen, "") : ""}
    ${lijstElementen("Elementen zonder materiaal", r.zonder_materiaal, "Geen elementen zonder materiaal.")}
    ${lijstElementen("Elementen zonder verdieping", r.zonder_verdieping, "Geen elementen zonder verdieping.")}`;
}

/** Nieuwe modelversie: wat is verdwenen en wat is erbij gekomen ten opzichte van de vorige versie. */
export function versieHtml(v: Versievergelijking | null | undefined): string {
  if (!v?.vorige) return "";
  const rij = (e: { global_id: string; ifc_klasse: string; naam: string | null }, extra = "") =>
    `<li>${esc(e.naam ?? "(geen naam)")} <span class="klein">${esc(e.ifc_klasse)} · ${esc(e.global_id)}</span>${extra}</li>`;
  const verdwenen = v.verdwenen.length
    ? `<div class="waarsch"><ul>${v.verdwenen.map((e) => rij(e, e.had_handmatige_koppelingen
      ? ` <strong data-testid="had-koppelingen">– had handmatige koppelingen</strong>` : "")).join("")}</ul></div>`
    : `<p class="leeg">Geen elementen verdwenen.</p>`;
  const nieuw = v.nieuw.length ? `<ul>${v.nieuw.map((e) => rij(e)).join("")}</ul>` : `<p class="leeg">Geen nieuwe elementen.</p>`;
  return `<section data-testid="versievergelijking">
    <h3>Ten opzichte van de vorige modelversie</h3>
    <p class="klein">Elementen worden teruggevonden op GlobalId. Handmatige koppelingen blijven staan.</p>
    <h3>Niet meer in het model (${v.verdwenen.length})</h3>${verdwenen}
    <h3>Nieuw in het model (${v.nieuw.length})</h3>${nieuw}
  </section>`;
}

const STATUS_TEKST: Record<Koppelstatus, string> = {
  automatisch: "automatisch", handmatig: "handmatig", "niet gekoppeld": "niet gekoppeld",
};

export function statusTellingTekst(status: Record<string, Koppelstatus>): string {
  const t = telStatus(status);
  return `${t.automatisch} automatisch · ${t.handmatig} handmatig · ${t["niet gekoppeld"]} niet gekoppeld`;
}

export interface KoppelPaneel {
  guids: string[];
  /** Naam van het element als er één geselecteerd is. */
  naam: string | null;
  overzicht: KoppelOverzicht;
  regels: Map<string, Calculatieregel>;
  meetwijzen: MeetwijzeInfo[];
  /** Online demo: koppelingen alleen ter inzage. */
  alleenInzage: boolean;
}

/** Paneel Koppelingen voor de selectie: lijst, toevoegen, verwijderen, zelfde type, terug naar automatisch. */
export function koppelPaneelHtml(p: KoppelPaneel): string {
  const meldingen = p.overzicht.meldingen.length
    ? `<details class="pset"><summary class="afwijking">Koppeltabel: ${p.overzicht.meldingen.length} melding(en)</summary>
       <ul>${p.overzicht.meldingen.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></details>` : "";
  const inzage = p.alleenInzage
    ? `<p class="waarsch" data-testid="alleen-inzage">Online demo: koppelingen alleen ter inzage. Koppelen en bewaren kan in de lokale tool.</p>` : "";
  if (!p.guids.length) {
    return `<h2>Koppelingen</h2><p class="klein" data-testid="koppel-overzicht">${esc(statusTellingTekst(p.overzicht.status))}</p>
      ${inzage}<p class="leeg">Klik op een element om de koppelingen te zien en te wijzigen.</p>${meldingen}`;
  }
  const statussen = p.guids.map((g) => p.overzicht.status[g] ?? "niet gekoppeld");
  const soorten = [...new Set(statussen)];
  const statusTekst = soorten.length === 1 ? STATUS_TEKST[soorten[0]]
    : soorten.map((s) => `${statussen.filter((x) => x === s).length} ${STATUS_TEKST[s]}`).join(", ");
  const naam = p.guids.length === 1 ? esc(p.naam ?? "(geen naam)") : `${p.guids.length} elementen geselecteerd`;
  const meetwijzeNaam = new Map(p.meetwijzen.map((m) => [m.naam, m.omschrijving]));
  const rijen = koppelingenVanSelectie(p.overzicht.koppelingen, p.guids).map((k) => {
    const regel = p.regels.get(k.calculatieregel_id);
    const h = regel ? hoeveelheidVan(regel, k.hoeveelheidskolom) : null;
    const kolom = k.hoeveelheidskolom ?? "hoofd";
    const aantal = p.guids.length > 1 ? `<span class="klein"> (${k.aantal} van ${p.guids.length})</span>` : "";
    const bron = k.bronnen.map((b) => `<span class="label-bron ${esc(b)}">${esc(b)}</span>`).join(" ");
    const weg = p.alleenInzage ? "" : `<td><button type="button" class="weg" data-actie="verwijderen" title="Koppeling verwijderen"
      data-regel="${esc(k.calculatieregel_id)}" data-kolom="${esc(k.hoeveelheidskolom ?? "")}">×</button></td>`;
    return `<tr data-testid="koppeling-${esc(k.calculatieregel_id)}-${esc(kolom)}">
      <td><strong>${esc(k.calculatieregel_id)}</strong><span class="titel">${esc(regel?.titel ?? "(regel niet gevonden)")}</span></td>
      <td>${esc(h?.naam ?? k.hoeveelheidskolom ?? "")}${h?.eenheid ? ` <span class="klein">${esc(eenheidTekst(h.eenheid))}</span>` : ""}${aantal}</td>
      <td>${esc(meetwijzeNaam.get(k.meetwijze ?? "") ?? k.meetwijze ?? "–")}</td><td>${bron}</td>${weg}</tr>`;
  }).join("");
  const tabel = rijen
    ? `<table class="koppel-tabel"><tr><th>Regel</th><th>Hoeveelheid</th><th>Meetwijze</th><th>Bron</th>${p.alleenInzage ? "" : "<th></th>"}</tr>${rijen}</table>`
    : `<p class="waarsch" data-testid="geen-koppelingen">Niet gekoppeld: dit telt nog niet mee in de uittrekstaat.</p>`;
  const formulier = p.alleenInzage ? "" : `
    <h3>Koppeling toevoegen</h3>
    <div class="koppel-form">
      <label>Calculatieregel (zoek op nummer of omschrijving)
        <input type="search" data-testid="regel-zoeken" placeholder="bijv. 21.05 of kalkzandsteen" autocomplete="off"></label>
      <ul class="regel-lijst" data-testid="regel-lijst"></ul>
      <p class="klein" data-testid="gekozen-regel"></p>
      <label>Hoeveelheid <select data-testid="hoeveelheid" disabled></select></label>
      <label>Meetwijze <select data-testid="meetwijze" disabled></select></label>
      <button type="button" class="knop primair" data-actie="koppelen" disabled>Koppelen</button>
    </div>`;
  const handmatig = new Set(p.overzicht.handmatig ?? []);
  const heeftHandmatig = p.guids.some((g) => handmatig.has(g));
  return `<h2>Koppelingen</h2>
    <p class="klein">${naam} · status: <span data-testid="koppelstatus">${esc(statusTekst)}</span></p>
    ${inzage}${tabel}${formulier}
    <div class="koppel-knoppen">
      <button type="button" class="knop" data-actie="zelfde-type" title="Selectie uitbreiden met alle elementen met dezelfde typenaam">Alle elementen van dit type</button>
      ${p.alleenInzage ? "" : `<button type="button" class="knop" data-actie="automatisch" ${heeftHandmatig ? "" : "disabled"}
        title="Handmatige koppelingen van de selectie weggooien; de koppeltabel bepaalt weer">Terug naar automatisch</button>`}
    </div>
    <p class="klein">Handmatig wint altijd: zodra je bij een element iets wijzigt, zijn alle koppelingen van dat element handmatig.</p>
    ${meldingen}`;
}

export function regelLijstHtml(regels: Calculatieregel[], gekozen: string | null): string {
  return regels.map((r) => `<li data-regel="${esc(r.id)}" class="${r.id === gekozen ? "gekozen" : ""}">
    <strong>${esc(r.id)}</strong> ${esc(r.titel)}</li>`).join("");
}

export function hoeveelheidOptiesHtml(regel: Calculatieregel): string {
  return regel.hoeveelheden.map((h, i) => `<option value="${esc(h.kolom)}">${esc(h.naam)}${h.eenheid ? ` (${esc(eenheidTekst(h.eenheid))})` : ""}${i === 0 ? " – hoofdhoeveelheid" : ""}</option>`).join("");
}

/** Meetwijzen die bij de eenheid passen; de voorgestelde staat voorgeselecteerd. */
export function meetwijzeOptiesHtml(meetwijzen: MeetwijzeInfo[], eenheid: string | null): string {
  const voorstel = stelMeetwijzeVoor(meetwijzen, eenheid);
  return meetwijzenVoor(meetwijzen, eenheid).map((m) =>
    `<option value="${esc(m.naam)}" ${m.naam === voorstel ? "selected" : ""}>${esc(m.omschrijving)} (${esc(eenheidTekst(m.eenheid))})</option>`).join("");
}
