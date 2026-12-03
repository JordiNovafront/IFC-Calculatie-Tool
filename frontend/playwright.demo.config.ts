import { defineConfig } from "@playwright/test";

// Browsertests van de online demo (GitHub Pages): alleen statische bestanden uit dist-demo, géén backend.
// Vooraf: npm run build:demo (npm run e2e:demo doet dat zelf).
const poort = 8766;

export default defineConfig({
  testDir: "e2e-demo",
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
    command: `npx vite preview --mode demo --host 127.0.0.1 --port ${poort} --strictPort`,
    url: `http://127.0.0.1:${poort}/`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
