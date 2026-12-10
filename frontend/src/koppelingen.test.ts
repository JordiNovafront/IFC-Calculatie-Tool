import { describe, expect, it } from "vitest";
import {
  alleenNietGekoppeld, hoeveelheidVan, koppelingenVanSelectie, meetwijzenVoor, stelMeetwijzeVoor, telStatus, zelfdeType,
  zoekRegels, type Calculatieregel, type Koppeling, type MeetwijzeInfo,
} from "./koppelingen";
import type { BoomElement } from "./modelboom";

const regels: Calculatieregel[] = [
  { id: "21.05", hoofdstuk: "21", titel: "Kolommen / wanden in het werk gestort", hoeveelheden: [
    { naam: "tot. M2", kolom: "J", eenheid: "m2" }, { naam: "beton", kolom: "M", eenheid: "m3" }, { naam: "tot. Wap.", kolom: "N", eenheid: "kg" }] },
  { id: "21.08", hoofdstuk: "21", titel: "Wapening/beton", hoeveelheden: [{ naam: "tot.", kolom: "H", eenheid: "m2" }] },
  { id: "22.03", hoofdstuk: "22", titel: "Kalkzandsteen wanden 100 mm", hoeveelheden: [{ naam: "tot.", kolom: "H", eenheid: null }] },
  { id: "30.04", hoofdstuk: "30", titel: "Houten kozijnen", hoeveelheden: [{ naam: "tot.", kolom: "H", eenheid: "m2" }, { naam: "aantal", kolom: "C", eenheid: "st" }] },
];

const meetwijzen: MeetwijzeInfo[] = [
  { naam: "aantal", eenheid: "st", omschrijving: "Aantal" },
  { naam: "lengte", eenheid: "m1", omschrijving: "Lengte" },
  { naam: "volume_bruto", eenheid: "m3", omschrijving: "Volume bruto" },
  { naam: "volume_netto", eenheid: "m3", omschrijving: "Volume netto" },
  { naam: "zijvlak_bruto_per_zijde", eenheid: "m2", omschrijving: "Zijvlak bruto, 1 zijde" },
  { naam: "wapening_via_kengetal", eenheid: "kg", omschrijving: "Wapening via kengetal" },
];

const el = (g: string, type_naam: string | null, onderdeel_van: string | null = null): BoomElement =>
  ({ global_id: g, ifc_klasse: "IfcWall", naam: g, type_naam, materiaal: null, verdieping: null, soort: "wand", onderdeel_van });

describe("zoekRegels", () => {
  it("vindt op het begin van het id, dat eerst", () => {
    expect(zoekRegels(regels, "21.0").map((r) => r.id)).toEqual(["21.05", "21.08"]);
  });
  it("vindt op een deel van de titel, hoofdletters maken niet uit", () => {
    expect(zoekRegels(regels, "KALKZANDSTEEN").map((r) => r.id)).toEqual(["22.03"]);
    expect(zoekRegels(regels, "wanden").map((r) => r.id)).toEqual(["21.05", "22.03"]);
  });
  it("id-treffers vóór titel-treffers", () => {
    const extra = [...regels, { id: "40.01", hoofdstuk: "40", titel: "Afwerking 30.04 kozijn", hoeveelheden: [] }];
    expect(zoekRegels(extra, "30.04").map((r) => r.id)).toEqual(["30.04", "40.01"]);
  });
  it("lege zoekterm: niets (de lijst is te lang om alles te tonen)", () => {
    expect(zoekRegels(regels, "  ")).toEqual([]);
  });
  it("hoogstens het opgegeven aantal", () => {
    expect(zoekRegels(regels, "2", 2)).toHaveLength(2);
  });
});

describe("meetwijze-voorstel op eenheid", () => {
  it("alleen meetwijzen met dezelfde eenheid", () => {
    expect(meetwijzenVoor(meetwijzen, "m3").map((m) => m.naam)).toEqual(["volume_bruto", "volume_netto"]);
  });
  it("eenheid onbekend in het template: alle meetwijzen", () => {
    expect(meetwijzenVoor(meetwijzen, null)).toHaveLength(meetwijzen.length);
  });
  it("voorstel: de eerste die past", () => {
    expect(stelMeetwijzeVoor(meetwijzen, "st")).toBe("aantal");
    expect(stelMeetwijzeVoor(meetwijzen, "kg")).toBe("wapening_via_kengetal");
    expect(stelMeetwijzeVoor(meetwijzen, "m2")).toBe("zijvlak_bruto_per_zijde");
  });
  it("geen passende meetwijze: geen voorstel", () => {
    expect(stelMeetwijzeVoor(meetwijzen, "ha")).toBeNull();
  });
});

describe("filter niet gekoppeld", () => {
  const elementen = [el("a", "T1"), el("b", "T1"), el("c", null), el("a-laag", null, "a")];
  const status = { a: "automatisch", b: "niet gekoppeld", c: "handmatig" } as const;
  it("alleen de elementen zonder koppeling", () => {
    expect(alleenNietGekoppeld(elementen, status).map((e) => e.global_id)).toEqual(["b"]);
  });
  it("element zonder status telt als niet gekoppeld; onderdelen niet", () => {
    expect(alleenNietGekoppeld([...elementen, el("d", null)], status).map((e) => e.global_id)).toEqual(["b", "d"]);
  });
  it("telling per status", () => {
    expect(telStatus(status)).toEqual({ automatisch: 1, handmatig: 1, "niet gekoppeld": 1 });
  });
});

describe("selectie", () => {
  it("alle elementen van hetzelfde type (zonder onderdelen)", () => {
    const elementen = [el("a", "T1"), el("b", "T1"), el("c", "T2"), el("x", "T1", "a")];
    expect(zelfdeType(elementen, ["a"])).toEqual(["a", "b"]);
    expect(zelfdeType(elementen, ["a", "c"])).toEqual(["a", "c", "b"]);  // selectie eerst, daarna wat erbij komt
  });
  it("element zonder typenaam: alleen zichzelf", () => {
    expect(zelfdeType([el("a", null), el("b", null)], ["a"])).toEqual(["a"]);
  });

  const k = (g: string, regel: string, kolom: string | null, meetwijze: string, bron = "automatisch"): Koppeling =>
    ({ global_id: g, calculatieregel_id: regel, hoeveelheidskolom: kolom, meetwijze, meegenomen: true, reden_uitgesloten: null, bron });
  it("koppelingen van de selectie samengevat, met het aantal elementen", () => {
    const lijst = [k("a", "21.05", null, "zijvlak_bruto_2_zijden"), k("b", "21.05", null, "zijvlak_bruto_2_zijden", "handmatig"),
      k("a", "21.05", "M", "volume_netto"), k("z", "30.04", null, "oppervlak")];
    const s = koppelingenVanSelectie(lijst, ["a", "b"]);
    expect(s.map((r) => [r.calculatieregel_id, r.hoeveelheidskolom, r.meetwijze, r.aantal, r.bronnen])).toEqual([
      ["21.05", null, "zijvlak_bruto_2_zijden", 2, ["automatisch", "handmatig"]],
      ["21.05", "M", "volume_netto", 1, ["automatisch"]],
    ]);
  });
  it("naam en eenheid van de hoeveelheid (geen kolom = hoofdhoeveelheid)", () => {
    expect(hoeveelheidVan(regels[0], null)).toEqual({ naam: "tot. M2", kolom: "J", eenheid: "m2" });
    expect(hoeveelheidVan(regels[0], "N")?.naam).toBe("tot. Wap.");
    expect(hoeveelheidVan(regels[0], "Z")).toBeNull();
  });
});
