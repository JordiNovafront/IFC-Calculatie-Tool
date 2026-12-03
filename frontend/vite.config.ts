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
      const doel = resolve(__dirname, "public", "wasm");
      mkdirSync(doel, { recursive: true });
      for (const b of bestanden) copyFileSync(resolve(__dirname, "node_modules", "web-ifc", b), resolve(doel, b));
    },
  };
}

export default defineConfig({
  plugins: [kopieerWasm()],
  base: "./",
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 8000 },
  test: { include: ["src/**/*.test.ts"] },
});
