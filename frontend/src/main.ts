// Hoofdpagina: IFC openen, modelboom, eigenschappen, 3D-blok, importrapport en metingen.
import * as api from "./api";
import { filter, groepeer, type BoomElement, type Indeling } from "./modelboom";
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

function zetStatus(tekst: string, soort: "" | "ok" | "fout" = "") {
  status.textContent = tekst;
  status.className = `status ${soort}`;
}

const viewer = await Viewer.maak($("#viewer"));
viewer.onSelectie = (guids) => void toonSelectie(guids);
viewer.onMeting = (m) => { metingen.push(m); toonMetingen(); };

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
    await viewer.laadIfc(new Uint8Array(await bestand.arrayBuffer()), bestand.name);
    await toonSelectie([]);
    metingen = []; toonMetingen();
    const sec = ((performance.now() - start) / 1000).toLocaleString("nl-NL", { maximumFractionDigits: 1 });
    zetStatus(`Model geladen: ${bestand.name} – ${elementen.length} elementen (${sec} s)`, "ok");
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
  const groepen = groepeer(filter(elementen, zoekveld.value), indeling(), verdiepingVolgorde);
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
    await viewer.selecteer(nieuw);
    await toonSelectie(nieuw);
  }).catch((fout) => zetStatus(`Selecteren mislukt: ${(fout as Error).message}`, "fout"));
});
let boomWachtrij: Promise<void> = Promise.resolve();

// ---- Selectie: eigenschappen en 3D-blok ----
async function toonSelectie(guids: string[]) {
  const teller = ++selectieTeller;
  selectie = guids;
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
  vlak: "Vlak meten: dubbelklik op een vlak van een element. Sparingen in dat vlak worden afgetrokken.",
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

function toonMetingen() {
  paneelMetingen.hidden = !metingen.length;
  if (!metingen.length) return;
  const som = (s: Meting["eenheid"]) => metingen.filter((m) => m.eenheid === s).reduce((t, m) => t + m.waarde, 0);
  paneelMetingen.innerHTML = `<h3>Metingen</h3><table>
    ${metingen.map((m, i) => `<tr><td>${i + 1}. ${NAAM[m.soort]}</td><td class="getal">${metEenheid(m.waarde, m.eenheid)}</td></tr>`).join("")}
    <tr><th>Totaal oppervlak</th><th class="getal">${metEenheid(som("m2"), "m2")}</th></tr>
    <tr><th>Totaal lengte</th><th class="getal">${metEenheid(som("m1"), "m1")}</th></tr></table>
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
  aantalElementen: () => elementen.length,
};
