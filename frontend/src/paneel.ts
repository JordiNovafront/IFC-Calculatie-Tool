// Panelen: eigenschappen van een element, 3D-blok, importrapport en metingen.
import type { ElementDetail, Importrapport } from "./api";
import { getal, metEenheid } from "./opmaak";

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
