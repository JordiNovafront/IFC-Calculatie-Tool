import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Fase 1 – browsertests. Verwachte waarden uit tests/verwacht.json.
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const verwacht = JSON.parse(readFileSync(join(ROOT, "tests", "verwacht.json"), "utf-8"));
const tm = verwacht.testmodel;
const el = tm.elementen;
const TESTMODEL = join(ROOT, tm.bestanden.IFC4);

async function laadTestmodel(page: Page) {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(TESTMODEL);
  await expect(page.getByTestId("status")).toContainText("Model geladen", { timeout: 90_000 });
}

async function klikInModel(page: Page, globalId: string, relatief: [number, number, number]) {
  const punt = await page.evaluate(
    ([g, r]) => (window as any).__ifcTool.schermpuntVan(g, r),
    [globalId, relatief] as const,
  );
  expect(punt, "element niet in beeld").not.toBeNull();
  const vak = await page.getByTestId("viewer").boundingBox();
  await page.mouse.click(vak!.x + punt.x, vak!.y + punt.y);
}

test("model laden, betonwand aanklikken in 3D: paneel toont 9,00 m³ bruto en 8,55 m³ netto", async ({ page }) => {
  await laadTestmodel(page);
  await page.evaluate(() => (window as any).__ifcTool.kijkNaarVoorkant());
  // Een punt op de voorkant van de wand, links van de sparing (20 % van de lengte, halve hoogte).
  await klikInModel(page, el.betonwand.global_id, [0.2, 0.5, 1.0]);
  const paneel = page.getByTestId("eigenschappen");
  await expect(paneel).toContainText("Betonwand");
  await expect(paneel.getByTestId("maat-volume_bruto")).toContainText("9,00 m³");
  await expect(paneel.getByTestId("maat-volume_netto")).toContainText("8,55 m³");
  await expect(paneel.getByTestId("sparingen")).toContainText("Raamsparing");
  await expect(paneel.getByTestId("sparingen")).toContainText("Houten kozijn");
});

test("modelboom: verdieping met 5 elementen, zoeken op 'kolom' laat 1 element over", async ({ page }) => {
  await laadTestmodel(page);
  const boom = page.getByTestId("modelboom");
  await expect(boom.getByTestId("groep-00 Begane grond")).toContainText("(5)");
  await page.getByPlaceholder("Zoeken").fill("kolom");
  await expect(boom.locator("[data-guid]")).toHaveCount(1);
  await expect(boom.locator("[data-guid]")).toContainText("Betonkolom");
  await page.getByRole("radio", { name: "IFC-klasse" }).check();
  await expect(boom.getByTestId("groep-IfcColumn")).toContainText("(1)");
});

test("alleen selectie tonen: vloer en kolom zichtbaar, de rest verborgen; uit = alles weer zichtbaar", async ({ page }) => {
  await laadTestmodel(page);
  const knop = page.getByRole("button", { name: "Alleen selectie" });
  await expect(knop).toBeDisabled();
  const zichtbaar = () => page.evaluate(() => (window as any).__ifcTool.zichtbaar());
  const alles = await zichtbaar();
  expect(alles.length).toBeGreaterThanOrEqual(5);
  const boom = page.getByTestId("modelboom");
  await boom.locator(`[data-guid="${el.betonvloer.global_id}"]`).click();
  await boom.locator(`[data-guid="${el.betonkolom.global_id}"]`).click({ modifiers: ["Control"] });
  await expect(knop).toBeEnabled();
  await knop.click();
  await expect(knop).toHaveAttribute("aria-pressed", "true");
  await expect.poll(async () => (await zichtbaar()).sort()).toEqual([el.betonkolom.global_id, el.betonvloer.global_id].sort());
  // andere selectie terwijl de knop aan staat: alleen die is zichtbaar
  await boom.locator(`[data-guid="${el.betonwand.global_id}"]`).click();
  await expect.poll(zichtbaar).toEqual([el.betonwand.global_id]);
  await knop.click();
  await expect(knop).toHaveAttribute("aria-pressed", "false");
  await expect.poll(async () => (await zichtbaar()).length).toBe(alles.length);
});

test("klik in de modelboom: element oplichten en paneel met eigenschappen", async ({ page }) => {
  await laadTestmodel(page);
  await page.getByTestId("modelboom").locator(`[data-guid="${el.betonvloer.global_id}"]`).click();
  const paneel = page.getByTestId("eigenschappen");
  await expect(paneel.getByTestId("maat-volume_bruto")).toContainText("20,00 m³");
  await expect(paneel.getByTestId("maat-zijvlak_rondom")).toContainText("9,00 m²");
  await expect(paneel.getByTestId("maat-omtrek")).toContainText("36,00 m1");
  await expect(paneel.getByTestId("vergelijking")).toContainText("GrossVolume");
  await expect(paneel).toContainText("Qto_SlabBaseQuantities");
  await expect.poll(() => page.evaluate(() => (window as any).__ifcTool.geselecteerd())).toEqual([el.betonvloer.global_id]);
});

test("3D-blok: wand, vloer en kolom samen = 29,48 m³ bruto / 29,03 m³ netto", async ({ page }) => {
  await laadTestmodel(page);
  const boom = page.getByTestId("modelboom");
  await boom.locator(`[data-guid="${el.betonwand.global_id}"]`).click();
  await boom.locator(`[data-guid="${el.betonvloer.global_id}"]`).click({ modifiers: ["Control"] });
  await boom.locator(`[data-guid="${el.betonkolom.global_id}"]`).click({ modifiers: ["Control"] });
  const blok = page.getByTestId("3d-blok");
  await expect(blok).toContainText("3 elementen");
  await expect(blok).toContainText("29,48 m³");
  await expect(blok).toContainText("29,03 m³");
});

test("importrapport toont aantallen per klasse en verdiepingen", async ({ page }) => {
  await laadTestmodel(page);
  await page.getByRole("tab", { name: "Importrapport" }).click();
  const rapport = page.getByTestId("importrapport");
  await expect(rapport).toContainText("IfcWall");
  await expect(rapport.getByTestId("klasse-IfcWall")).toContainText("2");
  await expect(rapport).toContainText("00 Begane grond");
  await expect(rapport).toContainText("Geen elementen zonder geometrie");
});

test("vlak meten: zijvlak van de betonwand bruto 30,00 m², sparingen 1,50 m² apart, netto 28,50 m²", async ({ page }) => {
  await laadTestmodel(page);
  await page.evaluate(() => (window as any).__ifcTool.kijkNaarVoorkant());
  await page.getByRole("button", { name: "Vlak meten" }).click();
  const punt = await page.evaluate(
    ([g]) => (window as any).__ifcTool.schermpuntVan(g, [0.2, 0.5, 1.0]),
    [el.betonwand.global_id] as const,
  );
  const vak = await page.getByTestId("viewer").boundingBox();
  await page.mouse.move(vak!.x + punt.x, vak!.y + punt.y);
  await page.waitForTimeout(800);
  await page.mouse.dblclick(vak!.x + punt.x, vak!.y + punt.y);
  const meting = page.getByTestId("meting-1");
  await expect(meting.getByTestId("bruto")).toContainText("30,00 m²");
  await expect(meting.getByTestId("sparingen")).toContainText("1,50 m²");
  await expect(meting.getByTestId("netto")).toContainText("28,50 m²");
});

async function dubbelklikOpWand(page: Page, rel: [number, number, number]) {
  const punt = await page.evaluate(
    ([g, r]) => (window as any).__ifcTool.schermpuntVan(g, r),
    [el.betonwand.global_id, rel] as const,
  );
  expect(punt, "punt niet in beeld").not.toBeNull();
  const vak = await page.getByTestId("viewer").boundingBox();
  await page.mouse.move(vak!.x + punt.x, vak!.y + punt.y);
  await page.waitForTimeout(300);
  await page.mouse.dblclick(vak!.x + punt.x, vak!.y + punt.y);
  await page.waitForTimeout(300);
}

test("polygoon meten: de vier hoeken van de wand aanklikken (snappen naar hoekpunten) = 30,00 m²", async ({ page }) => {
  await laadTestmodel(page);
  await page.evaluate(() => (window as any).__ifcTool.kijkNaarVoorkant());
  await page.getByRole("button", { name: "Polygoon meten" }).click();
  // vlak dicht bij de hoeken van de voorkant klikken; de meting snapt naar de hoekpunten (wand 10,00 × 3,00 m)
  for (const r of [[0.01, 0.02], [0.99, 0.02], [0.99, 0.98], [0.01, 0.98]] as const) await dubbelklikOpWand(page, [r[0], r[1], 1.0]);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("metingen")).toContainText("30,00 m²");
});

test("lengte meten: twee punten op de wand, 8,00 m uit elkaar = 8,00 m1", async ({ page }) => {
  await laadTestmodel(page);
  await page.evaluate(() => (window as any).__ifcTool.kijkNaarVoorkant());
  await page.getByRole("button", { name: "Lengte meten" }).click();
  await dubbelklikOpWand(page, [0.1, 0.15, 1.0]);
  await dubbelklikOpWand(page, [0.9, 0.15, 1.0]);
  await expect(page.getByTestId("metingen")).toContainText("8,00 m1");
});

test("alles lokaal: geen verzoeken buiten deze computer", async ({ page }) => {
  const extern: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (!["127.0.0.1", "localhost"].includes(url.hostname) && !["blob:", "data:"].includes(url.protocol)) {
      extern.push(r.url());
    }
  });
  await laadTestmodel(page);
  await page.getByTestId("modelboom").locator(`[data-guid="${el.betonwand.global_id}"]`).click();
  await expect(page.getByTestId("eigenschappen")).toContainText("Betonwand");
  expect(extern).toEqual([]);
});

test("laadtijd projectmodel (alleen op de eigen pc, met IFC_PROJECTMODEL)", async ({ page }) => {
  const pad = process.env.IFC_PROJECTMODEL;
  test.skip(!pad, "Geen IFC_PROJECTMODEL opgegeven; deze test draait alleen lokaal met een echt projectmodel.");
  test.setTimeout(15 * 60_000);
  await page.goto("/");
  const start = Date.now();
  await page.locator("input[type=file]").setInputFiles(pad!);
  await expect(page.getByTestId("status")).toContainText("Model geladen", { timeout: 15 * 60_000 });
  const seconden = (Date.now() - start) / 1000;
  const aantal = await page.evaluate(() => (window as any).__ifcTool.aantalElementen());
  console.log(`LAADTIJD: ${seconden.toFixed(1)} s voor ${aantal} elementen (richtwaarde: onder 60 s)`);
  test.info().annotations.push({ type: "laadtijd", description: `${seconden.toFixed(1)} s, ${aantal} elementen` });
});
