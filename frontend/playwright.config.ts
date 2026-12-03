import { defineConfig } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// Browsertests fase 1. De backend draait op een eigen poort met een lege, tijdelijke projectenmap,
// zodat de tests nooit echte projecten raken. Vooraf: npm run build (de backend serveert frontend/dist).
const poort = 8765;
const projecten = mkdtempSync(join(tmpdir(), "ifc-e2e-"));

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  expect: { timeout: 30_000 },
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${poort}`,
    viewport: { width: 1400, height: 900 },
    launchOptions: { args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"] },
  },
  webServer: {
    command: `.venv/bin/python -m backend.app.main`,
    cwd: "..",
    url: `http://127.0.0.1:${poort}/api/modellen`,
    env: { POORT: String(poort), IFC_PROJECTEN_MAP: projecten },
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
