// Hoofdpagina: IFC openen, modelboom, eigenschappen, 3D-blok, importrapport en metingen.
import * as api from "./api";
import { alleenNietGekoppeld, zelfdeType, zoekRegels, type Calculatieregel, type KoppelOverzicht } from "./koppelingen";
import { filter, groepeer, metOnderdelen, naarElementen, zonderOnderdelen, type BoomElement, type Indeling } from "./modelboom";
import { metEenheid } from "./opmaak";
import {
  blokHtml, eigenschappenHtml, hoeveelheidOptiesHtml, koppelPaneelHtml, meetwijzeOptiesHtml, rapportHtml, regelLijstHtml,
  statusTellingTekst, versieHtml,
} from "./paneel";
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
const paneelKoppelingen = $("[data-testid=koppelingen]");
const projectKeuze = $<HTMLSelectElement>("[data-testid=project]");
const knopLaatste = $<HTMLButtonElement>("[data-actie=laatste-versie]");
const filterNietGekoppeld = $<HTMLInputElement>("[data-filter=niet-gekoppeld]");
const koppelTelling = $("[data-testid=koppel-telling]");

let modelId: string | null = null;
let elementen: BoomElement[] = [];
let verdiepingVolgorde: string[] = [];
let selectie: string[] = [];
let metingen: Meting[] = [];
let selectieTeller = 0;
let alleenSelectie = false;
const knopAlleen = $<HTMLButtonElement>("[data-actie=alleen-selectie]");
let projecten: api.Project[] = [];
let koppelOverzicht: KoppelOverzicht = { status: {}, koppelingen: [], meldingen: [], handmatig: [] };
let regels: Calculatieregel[] = [];
let regelMap = new Map<string, Calculatieregel>();
let meetwijzen: api.Regelinfo["meetwijzen"] = [];
let gekozenRegel: Calculatieregel | null = null;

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

// ---- IFC openen (in een project: nieuwe modelversie) ----
async function openBestand(bestand: File) {
  zetStatus(`"${bestand.name}" wordt ingelezen en gemeten…`);
  try {
    const start = performance.now();
    const antwoord = await api.upload(bestand, projectKeuze.value || null);
    await toonModel(antwoord.model_id, antwoord.project_id, antwoord.rapport, antwoord.versievergelijking,
      new Uint8Array(await bestand.arrayBuffer()), bestand.name, start);
  } catch (fout) {
    zetStatus(`Openen mislukt: ${(fout as Error).message}`, "fout");
  }
}

/** De laatste modelversie van het gekozen project openen (zonder opnieuw te uploaden). */
async function openLaatsteVersie() {
  const project = projecten.find((p) => p.project_id === projectKeuze.value);
  const versie = project?.versies?.at(-1);
  if (!project || !versie) return;
  zetStatus(`"${versie.bestandsnaam}" (project ${project.naam}) wordt geopend…`);
  try {
    const start = performance.now();
    const [rapport, vergelijking, bytes] = await Promise.all([
      api.rapport(versie.model_id), api.versievergelijking(versie.model_id), api.ifcBestand(versie.model_id)]);
    await toonModel(versie.model_id, project.project_id, rapport, vergelijking, bytes, versie.bestandsnaam, start);
  } catch (fout) {
    zetStatus(`Openen mislukt: ${(fout as Error).message}`, "fout");
  }
}

async function toonModel(id: string, project: string, rapport: api.Importrapport, vergelijking: api.Versievergelijking | undefined,
  bytes: Uint8Array, naam: string, start: number) {
  modelId = id;
  paneelRapport.innerHTML = rapportHtml(rapport) + versieHtml(vergelijking);
  verdiepingVolgorde = rapport.verdiepingen.map((v) => v.naam ?? "");
  const [els, overzicht] = await Promise.all([api.elementen(id), api.koppelingen(id), laadRegels()]);
  elementen = els; koppelOverzicht = overzicht;
  await laadProjecten(project);
  tekenBoom();
  zetStatus(`"${naam}" wordt in 3D geladen…`);
  zetAlleenSelectie(false);
  await viewer.laadIfc(bytes, naam);
  await toonSelectie([]);
  metingen = []; toonMetingen();
  const sec = ((performance.now() - start) / 1000).toLocaleString("nl-NL", { maximumFractionDigits: 1 });
  const projectNaam = projecten.find((p) => p.project_id === project)?.naam;
  zetStatus(`Model geladen: ${naam}${projectNaam ? ` (project ${projectNaam})` : ""} – ${zonderOnderdelen(elementen).length} elementen (${sec} s)`, "ok");
}

// ---- Projecten ----
async function laadProjecten(kies: string | null = projectKeuze.value || null) {
  if (api.DEMO) return;
  projecten = await api.projecten();
  projectKeuze.replaceChildren(new Option("Nieuw project (naam van het bestand)", ""),
    ...projecten.map((p) => new Option(`${p.naam} (${p.versies?.length ?? 0} versie${p.versies?.length === 1 ? "" : "s"})`, p.project_id)));
  projectKeuze.value = kies && projecten.some((p) => p.project_id === kies) ? kies : "";
  knopLaatsteBijwerken();
}

function knopLaatsteBijwerken() {
  knopLaatste.disabled = !projecten.find((p) => p.project_id === projectKeuze.value)?.versies?.length;
}

if (!api.DEMO) {
  void laadProjecten().catch((fout) => zetStatus(`Projecten ophalen mislukt: ${(fout as Error).message}`, "fout"));
  projectKeuze.addEventListener("change", knopLaatsteBijwerken);
  knopLaatste.addEventListener("click", () => void openLaatsteVersie());
  $("[data-actie=nieuw-project]").addEventListener("click", async () => {
    const naam = prompt("Naam van het nieuwe project:")?.trim();
    if (!naam) return;
    try {
      const p = await api.maakProject(naam);
      await laadProjecten(p.project_id);
      zetStatus(`Project "${p.naam}" aangemaakt. Open nu een IFC-bestand.`, "ok");
    } catch (fout) {
      zetStatus(`Project aanmaken mislukt: ${(fout as Error).message}`, "fout");
    }
  });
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
  document.querySelectorAll<HTMLElement>("[data-lokaal]").forEach((e) => (e.hidden = true));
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
  koppelTelling.textContent = statusTellingTekst(koppelOverzicht.status);
  let zichtbaar = filter(zonderOnderdelen(elementen), zoekveld.value);
  if (filterNietGekoppeld.checked) zichtbaar = alleenNietGekoppeld(zichtbaar, koppelOverzicht.status);
  const groepen = groepeer(zichtbaar, indeling(), verdiepingVolgorde);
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
      const status = koppelOverzicht.status[e.global_id] ?? "niet gekoppeld";
      li.dataset.status = status;
      const naam = document.createElement("span"); naam.className = "naam";
      const stip = document.createElement("span"); stip.className = `stip ${status.replace(" ", "-")}`; stip.title = `Koppeling: ${status}`;
      naam.append(stip, e.naam ?? "(geen naam)");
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
filterNietGekoppeld.addEventListener("change", tekenBoom);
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
  tekenKoppelingen();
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

// ---- Koppelingen ----
async function laadRegels() {
  if (regels.length) return;
  const info = await api.calculatieregels();
  regels = info.regels; meetwijzen = info.meetwijzen;
  regelMap = new Map(regels.map((r) => [r.id, r]));
}

function tekenKoppelingen() {
  if (!modelId) return;
  gekozenRegel = null;
  const naam = selectie.length === 1 ? elementen.find((e) => e.global_id === selectie[0])?.naam ?? null : null;
  paneelKoppelingen.innerHTML = koppelPaneelHtml({
    guids: selectie, naam, overzicht: koppelOverzicht, regels: regelMap, meetwijzen, alleenInzage: api.DEMO,
  });
}

const kp = <T extends Element = HTMLElement>(s: string) => paneelKoppelingen.querySelector(s) as T;

function kiesRegel(regel: Calculatieregel) {
  gekozenRegel = regel;
  kp("[data-testid=gekozen-regel]").textContent = `Gekozen: ${regel.id} ${regel.titel}`;
  kp("[data-testid=regel-lijst]").innerHTML = "";
  const hoeveelheid = kp<HTMLSelectElement>("[data-testid=hoeveelheid]");
  hoeveelheid.innerHTML = hoeveelheidOptiesHtml(regel);
  hoeveelheid.disabled = false;
  vulMeetwijzen();
}

function vulMeetwijzen() {
  const kolom = kp<HTMLSelectElement>("[data-testid=hoeveelheid]").value;
  const h = gekozenRegel?.hoeveelheden.find((x) => x.kolom === kolom);
  const meetwijze = kp<HTMLSelectElement>("[data-testid=meetwijze]");
  meetwijze.innerHTML = meetwijzeOptiesHtml(meetwijzen, h?.eenheid ?? null);
  meetwijze.disabled = !meetwijze.options.length;
  kp<HTMLButtonElement>("[data-actie=koppelen]").disabled = !meetwijze.options.length;
}

async function wijzig(actie: "toevoegen" | "verwijderen" | "automatisch", w: Omit<api.KoppelingWijziging, "global_ids">) {
  if (!modelId || !selectie.length) return;
  try {
    koppelOverzicht = await api.wijzigKoppelingen(modelId, actie, { global_ids: selectie, ...w });
    tekenBoom();
    tekenKoppelingen();
    const n = selectie.length === 1 ? "1 element" : `${selectie.length} elementen`;
    zetStatus(actie === "automatisch" ? `${n} terug naar automatisch.` : `Koppeling ${actie === "toevoegen" ? "toegevoegd aan" : "verwijderd bij"} ${n} (handmatig, bewaard).`, "ok");
  } catch (fout) {
    zetStatus(`Koppeling wijzigen mislukt: ${(fout as Error).message}`, "fout");
  }
}

paneelKoppelingen.addEventListener("input", (e) => {
  const t = e.target as HTMLElement;
  if (t.dataset.testid !== "regel-zoeken") return;
  kp("[data-testid=regel-lijst]").innerHTML = regelLijstHtml(zoekRegels(regels, (t as HTMLInputElement).value), gekozenRegel?.id ?? null);
});
paneelKoppelingen.addEventListener("change", (e) => {
  if ((e.target as HTMLElement).dataset.testid === "hoeveelheid") vulMeetwijzen();
});
paneelKoppelingen.addEventListener("click", async (e) => {
  const t = e.target as HTMLElement;
  const li = t.closest<HTMLElement>("[data-regel]");
  if (li && li.tagName === "LI") { const r = regelMap.get(li.dataset.regel!); if (r) kiesRegel(r); return; }
  const knop = t.closest<HTMLButtonElement>("button[data-actie]");
  if (!knop) return;
  switch (knop.dataset.actie) {
    case "koppelen":
      if (!gekozenRegel) return;
      await wijzig("toevoegen", {
        calculatieregel_id: gekozenRegel.id,
        hoeveelheidskolom: kp<HTMLSelectElement>("[data-testid=hoeveelheid]").value,
        meetwijze: kp<HTMLSelectElement>("[data-testid=meetwijze]").value,
      });
      break;
    case "verwijderen":
      await wijzig("verwijderen", { calculatieregel_id: knop.dataset.regel, hoeveelheidskolom: knop.dataset.kolom || null });
      break;
    case "automatisch":
      await wijzig("automatisch", {});
      break;
    case "zelfde-type": {
      const nieuw = zelfdeType(elementen, selectie);
      await viewer.selecteer(metOnderdelen(nieuw, elementen));
      await toonSelectie(nieuw);
      break;
    }
  }
});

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
// Per kant (links/rechts) een eigen rij tabbladen.
document.querySelectorAll<HTMLButtonElement>(".tabs [role=tab]").forEach((tab) =>
  tab.addEventListener("click", () => {
    const kant = tab.closest("aside")!;
    kant.querySelectorAll<HTMLButtonElement>(".tabs [role=tab]").forEach((t) => t.setAttribute("aria-selected", String(t === tab)));
    kant.querySelectorAll<HTMLElement>(":scope > [data-paneel]").forEach((p) => (p.hidden = p.dataset.paneel !== tab.dataset.tab));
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
  koppelstatus: () => koppelOverzicht.status,
};
