import { describe, expect, it } from "vitest";
import { filter, groepeer, metOnderdelen, naarElementen, zonderOnderdelen, type BoomElement } from "./modelboom";

const elementen: BoomElement[] = [
  { global_id: "a", ifc_klasse: "IfcWall", naam: "Betonwand", type_naam: "Betonwand 300", materiaal: "Beton", verdieping: "00 BG", soort: "wand" },
  { global_id: "b", ifc_klasse: "IfcSlab", naam: "Betonvloer", type_naam: null, materiaal: "Beton", verdieping: "00 BG", soort: "vloer" },
  { global_id: "c", ifc_klasse: "IfcColumn", naam: "Betonkolom", type_naam: "Kolom 400x400", materiaal: "Beton", verdieping: "01 Verdieping", soort: "kolom" },
  { global_id: "d", ifc_klasse: "IfcWall", naam: "Losse wand", type_naam: null, materiaal: null, verdieping: null, soort: "wand" },
];

describe("groepeer", () => {
  it("per verdieping, in de volgorde van het model, zonder verdieping achteraan", () => {
    const g = groepeer(elementen, "verdieping", ["00 BG", "01 Verdieping"]);
    expect(g.map((x) => [x.naam, x.elementen.length])).toEqual([
      ["00 BG", 2], ["01 Verdieping", 1], ["(geen verdieping)", 1],
    ]);
  });
  it("per IFC-klasse, op alfabet", () => {
    const g = groepeer(elementen, "klasse", []);
    expect(g.map((x) => [x.naam, x.elementen.length])).toEqual([
      ["IfcColumn", 1], ["IfcSlab", 1], ["IfcWall", 2],
    ]);
  });
});

describe("filter", () => {
  it("zoekt in naam, type, klasse, materiaal en GlobalId, hoofdletterongevoelig", () => {
    expect(filter(elementen, "KOLOM").map((e) => e.global_id)).toEqual(["c"]);
    expect(filter(elementen, "ifcwall").map((e) => e.global_id)).toEqual(["a", "d"]);
    expect(filter(elementen, "beton").length).toBe(3);
    expect(filter(elementen, "").length).toBe(4);
  });
});

describe("onderdelen (lagen) tellen niet los", () => {
  const metLagen: BoomElement[] = [
    ...elementen,
    { global_id: "w", ifc_klasse: "IfcWall", naam: "Spouwmuur", type_naam: null, materiaal: null, verdieping: "00 BG", soort: "wand" },
    { global_id: "w1", ifc_klasse: "IfcBuildingElementPart", naam: "Binnenblad", type_naam: null, materiaal: "Kalkzandsteen", verdieping: "00 BG", soort: "overig", onderdeel_van: "w" },
    { global_id: "w2", ifc_klasse: "IfcBuildingElementPart", naam: "Isolatie", type_naam: null, materiaal: "PIR", verdieping: "00 BG", soort: "overig", onderdeel_van: "w" },
  ];
  it("modelboom zonder de lagen", () => {
    expect(zonderOnderdelen(metLagen).map((e) => e.global_id)).toEqual(["a", "b", "c", "d", "w"]);
  });
  it("klik op een laag = het element", () => {
    expect(naarElementen(["a", "w1", "w2"], metLagen)).toEqual(["a", "w"]);
  });
  it("element oplichten met zijn lagen", () => {
    expect(metOnderdelen(["w", "a"], metLagen)).toEqual(["w", "w1", "w2", "a"]);
  });
});
