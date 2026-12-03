import { describe, expect, it } from "vitest";
import { som3dBlok, type ElementMaten } from "./api";

const maten = (waarden: Record<string, number>) => ({ waarden }) as unknown as ElementMaten;

describe("som3dBlok (online demo, zelfde regel als de backend)", () => {
  it("wand + vloer + kolom = 29,48 bruto / 29,03 netto", () => {
    const b = som3dBlok([
      maten({ volume_bruto: 9.0, volume_netto: 8.55 }),
      maten({ volume_bruto: 20.0, volume_netto: 20.0 }),
      maten({ volume_bruto: 0.48, volume_netto: 0.48 }),
    ]);
    expect(b.bruto).toBeCloseTo(29.48, 9);
    expect(b.netto).toBeCloseTo(29.03, 9);
    expect(b.aantal).toBe(3);
  });
  it("zonder netto telt bruto mee; zonder volume telt 0", () => {
    expect(som3dBlok([maten({ volume_bruto: 2 }), maten({})])).toEqual({ bruto: 2, netto: 2, aantal: 2 });
  });
});
