import { describe, expect, it } from "vitest";
import { naarIfcRichting, zoekVlak, type Vlak } from "./vlak";

const wand: Vlak[] = [
  { normaal: [0, -1, 0], bruto: 30, netto: 28.5 },
  { normaal: [0, 1, 0], bruto: 30, netto: 28.5 },
  { normaal: [0, 0, 1], bruto: 3, netto: 3 },
  { normaal: [0, 0, 1], bruto: 0, netto: 0.3 }, // borstwering in de sparing
  { normaal: [1, 0, 0], bruto: 0.9, netto: 0.9 },
];

describe("naarIfcRichting", () => {
  it("three.js (y omhoog) naar IFC (z omhoog): (x, y, z) -> (x, -z, y)", () => {
    expect(naarIfcRichting([0, 1, 0])).toEqual([0, -0, 1]);
    expect(naarIfcRichting([0, 0, 1])).toEqual([0, -1, 0]);
  });
});

describe("zoekVlak", () => {
  it("voorkant van de wand: zelfde richting en netto gemeten 28,50 -> bruto 30,00", () => {
    expect(zoekVlak(wand, [0, -1, 0], 28.5)).toEqual(wand[0]);
  });
  it("normaal mag omgekeerd zijn", () => {
    expect(zoekVlak(wand, [0, 1, 0], 28.5)?.bruto).toBe(30);
  });
  it("bij meerdere vlakken in dezelfde richting wint het netto-oppervlak dat past", () => {
    expect(zoekVlak(wand, [0, 0, 1], 0.3)).toEqual(wand[3]);
    expect(zoekVlak(wand, [0, 0, 1], 3.0)).toEqual(wand[2]);
  });
  it("geen passend vlak -> null", () => {
    expect(zoekVlak(wand, [0, 0, 1], 12)).toBeNull();
    expect(zoekVlak(wand, [0.7, 0.7, 0], 0.9)).toBeNull();
  });
});
