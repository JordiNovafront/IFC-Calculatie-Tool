// Hoofdpagina: IFC openen, modelboom, eigenschappen, 3D-blok, importrapport en metingen.
import * as api from "./api";
import { filter, groepeer, metOnderdelen, naarElementen, zonderOnderdelen, type BoomElement, type Indeling } from "./modelboom";
import { metEenheid } from "./opmaak";
import { blokHtml, eigenschappenHtml, rapportHtml } from "./paneel";
import { Viewer, type Meting, type Modus } from "./viewer";

const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector(s) as T;
const status = $("[data-testid=status]");
const boomLijst = $(".boom-lijst");
const zoekveld = $<HTMLInputElement>("input[type=search]");
const paneelEigenschappen = $("[data-testid=eigenschappen]");
const paneelBlok = $("[data-testid='3d-blok']");
const paneelMetingen = $("[data-testid=metingen]");
const paneelRapport = $("[data-testid=importrapport]");
const meethulp = $(".meethulp");

let modelId: string | null = null;
let elementen: BoomElement[] = [];
let verdiepingVolgorde: string[] = [];
let selectie: string[] = [];
let metingen: Meting[] = [];
let selectieTeller = 0;
let alleenSelectie = false;
const knopAlleen = $<HTMLButtonElement>("[data-actie=alleen-selectie]");

function zetStatus(tekst: string, soort: "" | "ok" | "fout" = "") {
  status.textContent = tekst;
  status.className = `status ${soort}`;
}

const viewer = await Viewer.maak($("#viewer"));
viewer.onSelectie = async (guids) => {
  // Klik op een laag (onderdeel) = het hele element: dat oplichten met al zijn lagen.
  const ouders = naarElementen(guids, elementen);
  const oplichten = metOnderdelen(ouders, elementen);
  if (oplichten.length !== guids.length || oplichten.some((g) => !guids.includes(g))) await viewer.selecteer(oplichten);
  await toonSelectie(ouders);
};
viewer.onMeting = (m) => { metingen.push(m); toonMetingen(); };
viewer.vlakkenVan = async (guid) => (modelId ? (await api.element(modelId, guid)).maten.vlakken ?? [] : []);

// ---- IFC openen ----
async function openBestand(bestand: File) {
  zetStatus(`"${bestand.name}" wordt ingelezen en gemeten…`);
  try {
    const start = performance.now();
    const antwoord = await api.upload(bestand);
    modelId = antwoord.model_id;
    paneelRapport.innerHTML = rapportHtml(antwoord.rapport);
    verdiepingVolgorde = antwoord.rapport.verdiepingen.map((v) => v.naam ?? "");
    elementen = await api.elementen(modelId);
    tekenBoom();
    zetStatus(`"${bestand.name}" wordt in 3D geladen…`);
    zetAlleenSelectie(false);
    await viewer.laadIfc(new Uint8Array(await bestand.arrayBuffer()), bestand.name);
    await toonSelectie([]);
    metingen = []; toonMetingen();
    const sec = ((performance.now() - start) / 1000).toLocaleString("nl-NL", { maximumFractionDigits: 1 });
    zetStatus(`Model geladen: ${bestand.name} – ${zonderOnderdelen(elementen).length} elementen (${sec} s)`, "ok");
  } catch (fout) {
    zetStatus(`Openen mislukt: ${(fout as Error).message}`, "fout");
  }
}

$<HTMLInputElement>("input[type=file]").addEventListener("change", (e) => {
  const input = e.target as HTMLInputElement;
  if (input.files?.[0]) void openBestand(input.files[0]);
  input.value = "";
});
const overlay = $(".sleep-overlay");
window.addEventListener("dragover", (e) => { e.preventDefault(); overlay.hidden = false; });
window.addEventListener("dragleave", (e) => { if (!e.relatedTarget) overlay.hidden = true; });
window.addEventListener("drop", (e) => {
  e.preventDefault(); overlay.hidden = true;
  const f = e.dataTransfer?.files[0];
  if (f) void openBestand(f);
});

// ---- Online demo: alleen het testmodel, zonder server ----
if (api.DEMO) {
  document.querySelectorAll<HTMLElement>("[data-demo]").forEach((e) => (e.hidden = false));
  zetStatus('Online demo: klik op "Testmodel openen". Eigen IFC-bestanden alleen in de lokale tool.');
  $("button[data-demo]").addEventListener("click", async () => {
    zetStatus("Testmodel wordt opgehaald…");
    const blob = await (await fetch(api.DEMO_IFC)).blob();
    await openBestand(new File([blob], "testmodel_ifc4.ifc"));
  });
}

// ---- Modelboom ----
function indeling(): Indeling {
  return ($<HTMLInputElement>("input[name=indeling]:checked").value as Indeling) ?? "verdieping";
}

function tekenBoom() {
  if (!elementen.length) return;
  const groepen = groepeer(filter(zonderOnderdelen(elementen), zoekveld.value), indeling(), verdiepingVolgorde);
  boomLijst.replaceChildren();
  if (!groepen.length) { boomLijst.innerHTML = `<p class="leeg">Geen elementen gevonden.</p>`; return; }
  for (const g of groepen) {
    const det = document.createElement("details");
    det.className = "groep"; det.open = true; det.dataset.testid = "groep-" + g.naam;
    det.setAttribute("data-testid", "groep-" + g.naam);
    const sum = document.createElement("summary");
    sum.innerHTML = `${g.naam.replace(/</g, "&lt;")} <span class="aantal">(${g.elementen.length})</span>`;
    det.append(sum);
    const ul = document.createElement("ul");
    for (const e of g.elementen) {
      const li = document.createElement("li");
      li.dataset.guid = e.global_id;
      li.title = [e.type_naam, e.materiaal].filter(Boolean).join(" · ");
      const naam = document.createElement("span"); naam.textContent = e.naam ?? "(geen naam)";
      const klasse = document.createElement("span"); klasse.className = "klasse";
      klasse.textContent = indeling() === "klasse" ? e.verdieping ?? "" : e.ifc_klasse;
      li.append(naam, klasse);
      if (selectie.includes(e.global_id)) li.classList.add("gekozen");
      ul.append(li);
    }
    det.append(ul);
    boomLijst.append(det);
  }
}

zoekveld.addEventListener("input", tekenBoom);
document.querySelectorAll("input[name=indeling]").forEach((r) => r.addEventListener("change", tekenBoom));
boomLijst.addEventListener("click", (e) => {
  const li = (e.target as HTMLElement).closest<HTMLElement>("[data-guid]");
  if (!li) return;
  const guid = li.dataset.guid!;
  const ctrl = (e as MouseEvent).ctrlKey || (e as MouseEvent).metaKey;
  // Klikken na elkaar afhandelen, zodat snel Ctrl+klikken geen elementen kwijtraakt.
  boomWachtrij = boomWachtrij.then(async () => {
    const nieuw = ctrl
      ? (selectie.includes(guid) ? selectie.filter((g) => g !== guid) : [...selectie, guid])
      : [guid];
    selectie = nieuw;
    await viewer.selecteer(metOnderdelen(nieuw, elementen), false, !ctrl);  // gewone klik: inzoomen op het element
    await toonSelectie(nieuw);
  }).catch((fout) => zetStatus(`Selecteren mislukt: ${(fout as Error).message}`, "fout"));
});
let boomWachtrij: Promise<void> = Promise.resolve();

// ---- Selectie: eigenschappen en 3D-blok ----
async function toonSelectie(guids: string[]) {
  const teller = ++selectieTeller;
  selectie = guids;
  knopAlleen.disabled = !guids.length && !alleenSelectie;
  if (alleenSelectie && guids.length) await viewer.toonAlleen(metOnderdelen(guids, elementen));
  document.querySelectorAll(".boom-lijst [data-guid]").forEach((li) =>
    li.classList.toggle("gekozen", guids.includes((li as HTMLElement).dataset.guid!)));
  if (!modelId || !guids.length) {
    paneelEigenschappen.innerHTML = `<p class="leeg">Klik op een element in het model of in de modelboom.</p>`;
    paneelBlok.hidden = true;
    return;
  }
  try {
    const laatste = guids[guids.length - 1];
    const [detail, blok] = await Promise.all([
      api.element(modelId, laatste),
      guids.length > 1 ? api.blok3d(modelId, guids) : Promise.resolve(null),
    ]);
    if (teller !== selectieTeller) return;
    paneelEigenschappen.innerHTML = eigenschappenHtml(detail);
    paneelBlok.hidden = !blok;
    if (blok) paneelBlok.innerHTML = blokHtml(blok);
  } catch (fout) {
    if (teller === selectieTeller) paneelEigenschappen.innerHTML = `<div class="waarsch">${(fout as Error).message}</div>`;
  }
}

// ---- Alleen selectie tonen ----
function zetAlleenSelectie(aan: boolean) {
  alleenSelectie = aan;
  knopAlleen.setAttribute("aria-pressed", String(aan));
  knopAlleen.classList.toggle("actief", aan);
  knopAlleen.disabled = !aan && !selectie.length;
}

knopAlleen.addEventListener("click", async () => {
  const aan = !alleenSelectie;
  zetAlleenSelectie(aan);
  if (aan) await viewer.toonAlleen(metOnderdelen(selectie, elementen));
  else await viewer.toonAlles();
});

// ---- Tabs ----
document.querySelectorAll<HTMLButtonElement>(".tabs [role=tab]").forEach((tab) =>
  tab.addEventListener("click", () => {
    document.querySelectorAll<HTMLButtonElement>(".tabs [role=tab]").forEach((t) =>
      t.setAttribute("aria-selected", String(t === tab)));
    document.querySelectorAll<HTMLElement>("[data-paneel]").forEach((p) => (p.hidden = p.dataset.paneel !== tab.dataset.tab));
  }));

// ---- Meten ----
const HULP: Record<Modus, string> = {
  selecteren: "",
  vlak: "Vlak meten: dubbelklik op een vlak van een element. Je ziet bruto, de sparingen in dat vlak apart, en netto.",
  polygoon: "Polygoon meten: dubbelklik punt voor punt; Enter = afronden, Esc = afbreken.",
  lengte: "Lengte meten: dubbelklik op het beginpunt en daarna op het eindpunt. Esc = afbreken.",
};
const NAAM = { vlak: "Vlak", polygoon: "Polygoon", lengte: "Lengte" } as const;

document.querySelectorAll<HTMLButtonElement>("[data-modus]").forEach((knop) =>
  knop.addEventListener("click", () => {
    const modus = knop.dataset.modus as Modus;
    viewer.setModus(modus);
    document.querySelectorAll<HTMLButtonElement>("[data-modus]").forEach((k) => {
      k.classList.toggle("actief", k === knop);
      k.setAttribute("aria-pressed", String(k === knop));
    });
    meethulp.textContent = HULP[modus];
    meethulp.hidden = !HULP[modus];
  }));

function metingRij(m: Meting, i: number): string {
  const kop = `<td>${i + 1}. ${NAAM[m.soort]}</td>`;
  if (m.soort !== "vlak") return `<tr data-testid="meting-${i + 1}">${kop}<td class="getal" colspan="3">${metEenheid(m.waarde, m.eenheid)}</td></tr>`;
  const bruto = m.brutoOnbekend ? `<span class="klein">onbekend</span>` : metEenheid(m.waarde, "m2");
  const sparingen = m.brutoOnbekend ? "–" : metEenheid(m.sparingen ?? 0, "m2");
  return `<tr data-testid="meting-${i + 1}">${kop}<td class="getal" data-testid="bruto">${bruto}</td>
    <td class="getal" data-testid="sparingen">${sparingen}</td><td class="getal" data-testid="netto">${metEenheid(m.netto ?? m.waarde, "m2")}</td></tr>`;
}

function toonMetingen() {
  paneelMetingen.hidden = !metingen.length;
  if (!metingen.length) return;
  const vlakken = metingen.filter((m) => m.soort === "vlak");
  const som = (f: (m: Meting) => number, lijst = metingen) => lijst.reduce((t, m) => t + f(m), 0);
  const polygonen = som((m) => (m.soort === "polygoon" ? m.waarde : 0));
  const lengtes = som((m) => (m.soort === "lengte" ? m.waarde : 0));
  paneelMetingen.innerHTML = `<h3>Metingen</h3>
    <table><tr><th></th><th class="getal">Bruto</th><th class="getal">Sparingen</th><th class="getal">Netto</th></tr>
    ${metingen.map(metingRij).join("")}
    ${vlakken.length ? `<tr><th>Totaal vlakken</th><th class="getal">${vlakken.some((m) => m.brutoOnbekend) ? "–" : metEenheid(som((m) => m.waarde, vlakken), "m2")}</th>
      <th class="getal">${vlakken.some((m) => m.brutoOnbekend) ? "–" : metEenheid(som((m) => m.sparingen ?? 0, vlakken), "m2")}</th>
      <th class="getal">${metEenheid(som((m) => m.netto ?? m.waarde, vlakken), "m2")}</th></tr>` : ""}
    ${polygonen ? `<tr><th>Totaal polygonen</th><th class="getal" colspan="3">${metEenheid(polygonen, "m2")}</th></tr>` : ""}
    ${lengtes ? `<tr><th>Totaal lengte</th><th class="getal" colspan="3">${metEenheid(lengtes, "m1")}</th></tr>` : ""}
    </table>
    <p class="klein">Vlak meten: bruto = het vlak zonder sparingen; sparingen apart; netto = bruto − sparingen.</p>
    <button type="button" class="knop" data-actie="wis">Metingen wissen</button>`;
  paneelMetingen.querySelector("[data-actie=wis]")!.addEventListener("click", () => {
    metingen = []; viewer.wisMetingen(); toonMetingen();
  });
}

// ---- Testhaken (Playwright) ----
(window as any).__ifcTool = {
  schermpuntVan: (g: string, r: [number, number, number]) => viewer.schermpuntVan(g, r),
  kijkNaarVoorkant: () => viewer.kijkNaarVoorkant(),
  geselecteerd: () => viewer.geselecteerd(),
  zichtbaar: () => viewer.zichtbaar(),
  aantalElementen: () => elementen.length,
};
