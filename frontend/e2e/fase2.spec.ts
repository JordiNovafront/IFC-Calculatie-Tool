import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Fase 2 – koppelen aan STABU. Elke test werkt in een eigen project (tijdelijke projectenmap, zie playwright.config.ts).
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const tm = JSON.parse(readFileSync(join(ROOT, "tests", "verwacht.json"), "utf-8")).testmodel;
const el = tm.elementen;
const TESTMODEL = join(ROOT, tm.bestanden.IFC4);

async function maakProject(page: Page, naam: string) {
  page.once("dialog", (d) => void d.accept(naam));
  await page.getByRole("button", { name: "Nieuw project…" }).click();
  await expect(page.getByTestId("status")).toContainText(`Project "${naam}" aangemaakt`);
  await expect(page.getByTestId("project").locator("option:checked")).toContainText(naam);
}

async function openTestmodel(page: Page) {
  await page.locator("input[type=file]").setInputFiles(TESTMODEL);
  await expect(page.getByTestId("status")).toContainText("Model geladen", { timeout: 90_000 });
}

const boomItem = (page: Page, guid: string) => page.getByTestId("modelboom").locator(`[data-guid="${guid}"]`);

async function kiesInBoom(page: Page, guid: string) {
  await page.getByRole("tab", { name: "Modelboom" }).click();
  await boomItem(page, guid).click();
  await page.getByRole("tab", { name: "Koppelingen" }).click();
}

test("testmodel: alle 5 elementen automatisch gekoppeld; wand naar 21.05 met m², beton en wapening", async ({ page }) => {
  await page.goto("/");
  await openTestmodel(page);
  await expect(page.getByTestId("koppel-telling")).toHaveText("5 automatisch · 0 handmatig · 0 niet gekoppeld");
  await expect(page.getByTestId("modelboom").locator("[data-status=automatisch]")).toHaveCount(5);
  await page.getByLabel("Alleen niet gekoppeld").check();
  await expect(page.getByTestId("modelboom").locator("[data-guid]")).toHaveCount(0);
  await page.getByLabel("Alleen niet gekoppeld").uncheck();

  await kiesInBoom(page, el.betonwand.global_id);
  const paneel = page.getByTestId("koppelingen");
  await expect(paneel.getByTestId("koppelstatus")).toHaveText("automatisch");
  // 21.05: hoofdhoeveelheid is tot. M1 (kolom G); de wand vult tot. M2 (J), beton (M) en wapening (Q).
  await expect(paneel.getByTestId("koppeling-21.05-J")).toContainText("Zijvlak");
  await expect(paneel.getByTestId("koppeling-21.05-M")).toContainText("Volume netto");
  await expect(paneel.getByTestId("koppeling-21.05-Q")).toContainText("kengetal");
});

test("handmatig koppelen → herladen → nog steeds handmatig; terug naar automatisch", async ({ page }) => {
  await page.goto("/");
  await maakProject(page, "E2E handmatig");
  await openTestmodel(page);
  await kiesInBoom(page, el.betonkolom.global_id);
  const paneel = page.getByTestId("koppelingen");
  await expect(paneel.getByTestId("koppeling-21.05-M")).toBeVisible();
  await expect(paneel.getByTestId("koppeling-21.05-J")).toHaveCount(0);

  // Kolom ook in m² (zijvlak rondom) op 21.05: zoeken, regel kiezen, hoeveelheid, meetwijze voorgesteld op eenheid.
  await paneel.getByTestId("regel-zoeken").fill("21.05");
  await paneel.locator('[data-testid=regel-lijst] [data-regel="21.05"]').click();
  await expect(paneel.getByTestId("gekozen-regel")).toContainText("21.05");
  await expect(paneel.getByTestId("hoeveelheid")).toHaveValue("G");  // hoofdhoeveelheid voorgekozen
  await paneel.getByTestId("hoeveelheid").selectOption("J");
  const opties = await paneel.getByTestId("meetwijze").locator("option").allTextContents();
  expect(opties.length).toBeGreaterThan(1);
  expect(opties.every((o) => o.includes("m²"))).toBe(true);
  await paneel.getByTestId("meetwijze").selectOption("zijvlak_rondom");
  await paneel.getByRole("button", { name: "Koppelen" }).click();

  await expect(paneel.getByTestId("koppelstatus")).toHaveText("handmatig");
  await expect(paneel.getByTestId("koppeling-21.05-J")).toContainText("Zijvlak rondom");
  await expect(paneel.getByTestId("koppeling-21.05-M")).toContainText("handmatig");  // de automatische zijn overgenomen
  await expect(boomItem(page, el.betonkolom.global_id)).toHaveAttribute("data-status", "handmatig");

  // Herladen: project kiezen en de laatste versie openen (zonder opnieuw te uploaden).
  await page.reload();
  await page.getByTestId("project").selectOption({ label: "E2E handmatig (1 versie)" });
  await page.getByRole("button", { name: "Laatste versie openen" }).click();
  await expect(page.getByTestId("status")).toContainText("Model geladen", { timeout: 90_000 });
  await expect(boomItem(page, el.betonkolom.global_id)).toHaveAttribute("data-status", "handmatig");
  await kiesInBoom(page, el.betonkolom.global_id);
  await expect(paneel.getByTestId("koppeling-21.05-J")).toContainText("Zijvlak rondom");

  // Nieuwe modelversie in hetzelfde project: handmatig blijft staan.
  await openTestmodel(page);
  await expect(page.getByTestId("project").locator("option:checked")).toContainText("E2E handmatig (2 versies)");
  await expect(boomItem(page, el.betonkolom.global_id)).toHaveAttribute("data-status", "handmatig");
  await page.getByRole("tab", { name: "Importrapport" }).click();
  await expect(page.getByTestId("versievergelijking")).toContainText("Geen elementen verdwenen");

  await kiesInBoom(page, el.betonkolom.global_id);
  await paneel.getByRole("button", { name: "Terug naar automatisch" }).click();
  await expect(paneel.getByTestId("koppelstatus")).toHaveText("automatisch");
  await expect(paneel.getByTestId("koppeling-21.05-J")).toHaveCount(0);
});

test("filter niet gekoppeld: kozijn zonder koppelingen is rood en blijft als enige over", async ({ page }) => {
  await page.goto("/");
  await maakProject(page, "E2E filter");
  await openTestmodel(page);
  await kiesInBoom(page, el.houten_kozijn.global_id);
  const paneel = page.getByTestId("koppelingen");
  const knoppen = paneel.locator("button[data-actie=verwijderen]");
  await expect(knoppen).toHaveCount(2);
  await knoppen.first().click();
  await expect(knoppen).toHaveCount(1);
  await knoppen.first().click();
  await expect(paneel.getByTestId("geen-koppelingen")).toBeVisible();
  await expect(paneel.getByTestId("koppelstatus")).toHaveText("niet gekoppeld");
  await expect(paneel.getByRole("button", { name: "Terug naar automatisch" })).toBeEnabled();
  await expect(page.getByTestId("koppel-telling")).toHaveText("4 automatisch · 0 handmatig · 1 niet gekoppeld");

  await page.getByLabel("Alleen niet gekoppeld").check();
  const lijst = page.getByTestId("modelboom").locator("[data-guid]");
  await expect(lijst).toHaveCount(1);
  await expect(lijst).toContainText("Houten kozijn");
  await expect(lijst.locator(".stip")).toHaveCSS("background-color", "rgb(198, 40, 40)");
});

test("selectie uitbreiden met alle elementen van hetzelfde type", async ({ page }) => {
  await page.goto("/");
  await openTestmodel(page);
  await kiesInBoom(page, el.betonwand.global_id);
  await page.getByTestId("koppelingen").getByRole("button", { name: "Alle elementen van dit type" }).click();
  // In het testmodel heeft elk element een eigen type: de selectie blijft 1 element.
  await expect(page.getByTestId("koppelingen")).toContainText("Betonwand");
  await expect(page.getByTestId("modelboom").locator("li.gekozen")).toHaveCount(1);
});
