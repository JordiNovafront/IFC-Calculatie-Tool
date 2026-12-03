import { describe, expect, it } from "vitest";
import { eenheidTekst, getal, lengtePolylijn, oppervlakDriehoeken, oppervlakPolygoon } from "./opmaak";

describe("getal", () => {
  it("toont Nederlandse notatie met twee decimalen", () => {
    expect(getal(9)).toBe("9,00");
    expect(getal(8.55)).toBe("8,55");
    expect(getal(1234.5)).toBe("1.234,50");
    expect(getal(0.036143, 3)).toBe("0,036");
  });
  it("geeft een streepje als er geen waarde is", () => {
    expect(getal(null)).toBe("–");
    expect(getal(undefined)).toBe("–");
  });
});

describe("eenheidTekst", () => {
  it("zet m2 en m3 om naar m² en m³", () => {
    expect(eenheidTekst("m2")).toBe("m²");
    expect(eenheidTekst("m3")).toBe("m³");
    expect(eenheidTekst("m1")).toBe("m1");
    expect(eenheidTekst("st")).toBe("st");
  });
});

describe("oppervlakPolygoon", () => {
  it("rechthoek 2 x 3 m in het platte vlak = 6,00 m²", () => {
    const punten = [[0, 0, 0], [2, 0, 0], [2, 3, 0], [0, 3, 0]] as [number, number, number][];
    expect(oppervlakPolygoon(punten)).toBeCloseTo(6, 9);
  });
  it("dezelfde rechthoek schuin in de ruimte = ook 6,00 m²", () => {
    const h = Math.SQRT1_2;
    const punten = [[0, 0, 0], [2, 0, 0], [2, 3 * h, 3 * h], [0, 3 * h, 3 * h]] as [number, number, number][];
    expect(oppervlakPolygoon(punten)).toBeCloseTo(6, 9);
  });
  it("L-vorm (niet convex) = 5,00 m²", () => {
    const punten = [[0, 0, 0], [3, 0, 0], [3, 1, 0], [1, 1, 0], [1, 3, 0], [0, 3, 0]] as [number, number, number][];
    expect(oppervlakPolygoon(punten)).toBeCloseTo(5, 9);
  });
  it("minder dan drie punten = 0", () => {
    expect(oppervlakPolygoon([[0, 0, 0], [1, 0, 0]])).toBe(0);
  });
});

describe("lengtePolylijn", () => {
  it("telt de stukken op", () => {
    expect(lengtePolylijn([[0, 0, 0], [3, 0, 0], [3, 4, 0]])).toBeCloseTo(7, 9);
  });
});

describe("oppervlakDriehoeken", () => {
  it("wandvlak 10 × 3 m met een gat van 1,00 × 1,50 m geeft 28,50 m²", () => {
    // buitenrand 0..10 × 0..3, gat x 4,5..5,5 en z 0,9..2,4; opgebouwd uit 4 rechthoeken rond het gat
    const rechthoek = (x0: number, x1: number, z0: number, z1: number) =>
      [x0, 0, z0, x1, 0, z0, x1, 0, z1, x0, 0, z0, x1, 0, z1, x0, 0, z1];
    const p = [
      ...rechthoek(0, 4.5, 0, 3), ...rechthoek(5.5, 10, 0, 3),
      ...rechthoek(4.5, 5.5, 0, 0.9), ...rechthoek(4.5, 5.5, 2.4, 3),
    ];
    expect(oppervlakDriehoeken(p)).toBeCloseTo(28.5, 9);
  });
  it("met indices (gedeelde hoekpunten)", () => {
    expect(oppervlakDriehoeken([0, 0, 0, 2, 0, 0, 2, 3, 0, 0, 3, 0], [0, 1, 2, 0, 2, 3])).toBeCloseTo(6, 9);
  });
});
