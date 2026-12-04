import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Online demo (stap 1g): zelfde waarden als de lokale tool, maar zonder server.
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const verwacht = JSON.parse(readFileSync(join(ROOT, "tests", "verwacht.json"), "utf-8"));
const el = verwacht.testmodel.elementen;

test("demo: testmodel openen, wand 9,00 / 8,55 m³, 3D-blok, vlak meten 30,00 bruto / 1,50 sparing / 28,50 netto, niets extern", async ({ page }) => {
  const extern: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (!["127.0.0.1", "localhost"].includes(url.hostname) && !["blob:", "data:"].includes(url.protocol)) extern.push(r.url());
  });
  await page.goto("/");
  await expect(page.getByTestId("status")).toContainText("Online demo");
  await page.getByRole("button", { name: "Testmodel openen" }).click();
  await expect(page.getByTestId("status")).toContainText("Model geladen", { timeout: 90_000 });

  await page.evaluate(() => (window as any).__ifcTool.kijkNaarVoorkant());
  const punt = await page.evaluate(([g]) => (window as any).__ifcTool.schermpuntVan(g, [0.2, 0.5, 1.0]), [el.betonwand.global_id] as const);
  const vak = (await page.getByTestId("viewer").boundingBox())!;
  await page.mouse.click(vak.x + punt.x, vak.y + punt.y);
  const paneel = page.getByTestId("eigenschappen");
  await expect(paneel.getByTestId("maat-volume_bruto")).toContainText("9,00 m³");
  await expect(paneel.getByTestId("maat-volume_netto")).toContainText("8,55 m³");

  const boom = page.getByTestId("modelboom");
  await boom.locator(`[data-guid="${el.betonvloer.global_id}"]`).click({ modifiers: ["Control"] });
  await boom.locator(`[data-guid="${el.betonkolom.global_id}"]`).click({ modifiers: ["Control"] });
  await expect(page.getByTestId("3d-blok")).toContainText("29,48 m³");
  await expect(page.getByTestId("3d-blok")).toContainText("29,03 m³");

  await page.getByRole("button", { name: "Vlak meten" }).click();
  await page.mouse.move(vak.x + punt.x, vak.y + punt.y);
  await page.waitForTimeout(500);
  await page.mouse.dblclick(vak.x + punt.x, vak.y + punt.y);
  await expect(page.getByTestId("meting-1").getByTestId("bruto")).toContainText("30,00 m²");
  await expect(page.getByTestId("meting-1").getByTestId("sparingen")).toContainText("1,50 m²");
  await expect(page.getByTestId("meting-1").getByTestId("netto")).toContainText("28,50 m²");
  expect(extern).toEqual([]);
});

test("demo: een eigen IFC-bestand wordt niet geopend (alleen in de lokale tool)", async ({ page }) => {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles({ name: "project.ifc", mimeType: "application/octet-stream", buffer: Buffer.from("ISO-10303-21;") });
  await expect(page.getByTestId("status")).toContainText("alleen met het testmodel");
});
