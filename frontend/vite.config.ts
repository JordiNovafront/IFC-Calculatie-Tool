/// <reference types="vitest/config" />
import { copyFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

// web-ifc (WASM) wordt meegeleverd vanuit node_modules: niets van internet (alles lokaal).
function kopieerWasm(): Plugin {
  const bestanden = ["web-ifc.wasm", "web-ifc-mt.wasm"];
  return {
    name: "kopieer-web-ifc-wasm",
    buildStart() {
      const doel = resolve(import.meta.dirname, "public", "wasm");
      mkdirSync(doel, { recursive: true });
      for (const b of bestanden) copyFileSync(resolve(import.meta.dirname, "node_modules", "web-ifc", b), resolve(doel, b));
    },
  };
}

// Online demo (vite build --mode demo): het testmodel en de vooraf berekende waarden gaan mee in dist-demo/demo/.
// Alleen het testmodel; echte projecten komen nooit online.
function demoBestanden(): Plugin {
  return {
    name: "demo-bestanden",
    apply: (_, env) => env.mode === "demo",
    writeBundle(opties) {
      const doel = resolve(opties.dir!, "demo");
      mkdirSync(doel, { recursive: true });
      copyFileSync(resolve(import.meta.dirname, "demo-data", "testmodel.json"), resolve(doel, "testmodel.json"));
      copyFileSync(resolve(import.meta.dirname, "..", "tests", "testmodel", "testmodel_ifc4.ifc"), resolve(doel, "testmodel_ifc4.ifc"));
    },
  };
}

export default defineConfig(({ mode }) => ({
  plugins: [kopieerWasm(), demoBestanden()],
  base: "./",
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: mode === "demo" ? "dist-demo" : "dist", emptyOutDir: true, chunkSizeWarningLimit: 8000 },
  test: { include: ["src/**/*.test.ts"] },
}));
