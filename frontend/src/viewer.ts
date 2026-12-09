// 3D-viewer met That Open Engine. Alles draait lokaal: worker inline, web-ifc WASM uit /wasm/.
import "@thatopen/fragments/inline";
import * as OBC from "@thatopen/components";
import * as OBF from "@thatopen/components-front";
import * as FRAGS from "@thatopen/fragments";
import * as THREE from "three";
import { lengtePolylijn, oppervlakDriehoeken, oppervlakPolygoon, type Punt } from "./opmaak";
import { naarIfcRichting, zoekVlak, type Vlak } from "./vlak";

export type Modus = "selecteren" | "vlak" | "polygoon" | "lengte";

/** Een meting. Bij "vlak": waarde = bruto; netto en sparingen apart (bruto onbekend: alleen netto). */
export interface Meting {
  soort: "vlak" | "polygoon" | "lengte"; waarde: number; eenheid: "m2" | "m1";
  netto?: number; sparingen?: number; brutoOnbekend?: boolean;
}

type Wereld = OBC.SimpleWorld<OBC.SimpleScene, OBC.OrthoPerspectiveCamera, OBF.RendererWith2D>;

const punt = (v: THREE.Vector3): Punt => [v.x, v.y, v.z];

export class Viewer {
  readonly components = new OBC.Components();
  readonly wereld: Wereld;
  readonly fragments: OBC.FragmentsManager;
  readonly highlighter: OBF.Highlighter;
  readonly vlakken: OBF.AreaMeasurement;
  readonly lengtes: OBF.LengthMeasurement;
  modus: Modus = "selecteren";
  onSelectie: (guids: string[]) => void = () => {};
  onMeting: (m: Meting) => void = () => {};
  /** Vlakken (bruto/netto) van een element, op GlobalId; levert main.ts via de API. */
  vlakkenVan: (guid: string) => Promise<Vlak[]> = async () => [];
  private model: FRAGS.FragmentsModel | null = null;
  private vlakMarkeringen = new THREE.Group();
  /** Tijdens selecteren vanuit de modelboom: gebeurtenissen van de highlighter niet doorgeven. */
  private stil = false;

  private constructor(readonly container: HTMLElement) {
    const worlds = this.components.get(OBC.Worlds);
    this.wereld = worlds.create<OBC.SimpleScene, OBC.OrthoPerspectiveCamera, OBF.RendererWith2D>();
    this.wereld.scene = new OBC.SimpleScene(this.components);
    this.wereld.scene.setup();
    this.wereld.scene.three.background = null;
    this.wereld.renderer = new OBF.RendererWith2D(this.components, container);
    this.wereld.camera = new OBC.OrthoPerspectiveCamera(this.components);
    this.components.init();
    this.components.get(OBC.Grids).create(this.wereld);
    this.components.get(OBC.Raycasters).get(this.wereld);
    this.wereld.scene.three.add(this.vlakMarkeringen);

    this.fragments = this.components.get(OBC.FragmentsManager);
    this.highlighter = this.components.get(OBF.Highlighter);
    this.vlakken = this.components.get(OBF.AreaMeasurement);
    this.lengtes = this.components.get(OBF.LengthMeasurement);
  }

  static async maak(container: HTMLElement): Promise<Viewer> {
    const v = new Viewer(container);
    await v.init();
    return v;
  }

  private async init() {
    const { fragments, wereld } = this;
    fragments.init(await OBC.FragmentsManager.getWorker());
    wereld.camera.controls.addEventListener("update", () => fragments.core.update());
    fragments.list.onItemSet.add(({ value: model }) => {
      model.useCamera(wereld.camera.three);
      wereld.scene.three.add(model.object);
      fragments.core.update(true);
    });

    const ifcLoader = this.components.get(OBC.IfcLoader);
    await ifcLoader.setup({ autoSetWasm: false, wasm: { path: new URL("wasm/", document.baseURI).href, absolute: true } });

    this.highlighter.setup({
      world: wereld,
      selectMaterialDefinition: { color: new THREE.Color("#f59e0b"), renderedFaces: FRAGS.RenderedFaces.TWO, opacity: 1, transparent: false },
    });
    this.highlighter.multiple = "ctrlKey";
    this.highlighter.zoomToSelection = false;
    const sel = this.highlighter.events.select;
    sel.onHighlight.add(async (map) => {
      if (this.stil) return;
      this.onSelectie(await fragments.modelIdMapToGuids(map));
    });
    sel.onClear.add(() => { if (!this.stil) this.onSelectie([]); });

    for (const m of [this.vlakken, this.lengtes]) {
      m.world = wereld;
      m.enabled = false;
      m.mode = "free";
    }
    this.vlakken.list.onItemAdded.add((a) => {
      this.onMeting({ soort: "polygoon", waarde: oppervlakPolygoon([...a.points].map(punt)), eenheid: "m2" });
    });
    this.lengtes.list.onItemAdded.add((l) => {
      this.onMeting({ soort: "lengte", waarde: lengtePolylijn([punt(l.start), punt(l.end)]), eenheid: "m1" });
    });

    this.container.addEventListener("dblclick", () => this.dubbelklik());
    window.addEventListener("keydown", (e) => {
      if (e.key === "Enter") this.vlakken.endCreation();
      if (e.key === "Escape") { this.vlakken.cancelCreation(); this.lengtes.cancelCreation(); }
    });
  }

  /** Laad een IFC-bestand (bytes) in de viewer. Het origineel blijft ongewijzigd. */
  async laadIfc(bytes: Uint8Array, naam: string) {
    for (const [id] of this.fragments.list) await this.fragments.core.disposeModel(id);
    this.wisMetingen();
    const loader = this.components.get(OBC.IfcLoader);
    this.model = await loader.load(bytes, false, naam);
    await this.fragments.core.update(true);
    await this.zoomAlles();
  }

  async zoomAlles() {
    if (this.model) await this.wereld.camera.fitToItems();
  }

  setModus(modus: Modus) {
    this.modus = modus;
    this.highlighter.enabled = modus === "selecteren";
    this.vlakken.enabled = modus === "polygoon";
    this.lengtes.enabled = modus === "lengte";
    if (modus !== "polygoon") this.vlakken.cancelCreation();
    if (modus !== "lengte") this.lengtes.cancelCreation();
  }

  private async dubbelklik() {
    if (this.modus === "polygoon") await this.vlakken.create();
    else if (this.modus === "lengte") await this.lengtes.create();
    else if (this.modus === "vlak") await this.meetVlak();
  }

  /**
   * Vlak meten: netto = alle driehoeken van het aangeklikte element in hetzelfde vlak als het
   * aangeklikte punt (zelfde richting, binnen 1 mm). Bruto en de sparingen in dat vlak komen uit de
   * vlakken van de backend (Bastiaan, 04-12-2026: sparingen apart).
   */
  private async meetVlak() {
    const raycaster = this.components.get(OBC.Raycasters).get(this.wereld);
    const treffer = (await raycaster.castRay({ snappingClasses: [FRAGS.SnappingClass.FACE] })) as
      | (THREE.Intersection & { localId?: number; fragments?: FRAGS.FragmentsModel; facePoints?: Float64Array; faceIndices?: Uint16Array })
      | null;
    if (!treffer || treffer.localId === undefined || !treffer.fragments) return;
    const normaal = this.vlakNormaal(treffer);
    if (!normaal) return;
    const vlakIn3d = new THREE.Plane().setFromNormalAndCoplanarPoint(normaal, treffer.point);
    const meshes = (await treffer.fragments.getItemsGeometry([treffer.localId])).flat();
    const wereldMatrix = treffer.fragments.object.matrixWorld;
    const posities: number[] = [];
    const [a, b, c, ab, ac, n] = Array.from({ length: 6 }, () => new THREE.Vector3());
    for (const m of meshes) {
      if (!m.positions || !m.indices) continue;
      const matrix = new THREE.Matrix4().multiplyMatrices(wereldMatrix, m.transform);
      const p = (i: number, v: THREE.Vector3) =>
        v.set(m.positions![3 * i], m.positions![3 * i + 1], m.positions![3 * i + 2]).applyMatrix4(matrix);
      for (let k = 0; k + 2 < m.indices.length; k += 3) {
        p(m.indices[k], a); p(m.indices[k + 1], b); p(m.indices[k + 2], c);
        n.crossVectors(ab.subVectors(b, a), ac.subVectors(c, a));
        if (n.lengthSq() < 1e-12) continue;
        n.normalize();
        const opVlak = [a, b, c].every((v) => Math.abs(vlakIn3d.distanceToPoint(v)) < 0.001);
        if (opVlak && Math.abs(n.dot(normaal)) > 0.999) posities.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
      }
    }
    if (!posities.length) return;
    const netto = oppervlakDriehoeken(posities);
    // Bruto en sparingen uit de vlakken van de backend (vorm zonder sparingen).
    const [guid] = await treffer.fragments.getGuidsByLocalIds([treffer.localId]);
    const vlak = guid ? zoekVlak(await this.vlakkenVan(guid).catch(() => []), naarIfcRichting(punt(normaal)), netto) : null;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(posities), 3));
    this.vlakMarkeringen.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
      color: "#6528d7", transparent: true, opacity: 0.45, side: THREE.DoubleSide, depthTest: false,
    })));
    this.onMeting(vlak
      ? { soort: "vlak", waarde: vlak.bruto, netto, sparingen: Math.max(0, vlak.bruto - vlak.netto), eenheid: "m2" }
      : { soort: "vlak", waarde: netto, netto, brutoOnbekend: true, eenheid: "m2" });
  }

  /** Richting van het aangeklikte vlak: uit de raycast, of uit de driehoeken van het vlak. */
  private vlakNormaal(t: THREE.Intersection & { facePoints?: Float64Array; faceIndices?: Uint16Array }): THREE.Vector3 | null {
    if (t.normal) return t.normal.clone().normalize();
    if (t.face) return t.face.normal.clone().transformDirection(t.object.matrixWorld);
    const p = t.facePoints;
    if (!p || p.length < 9) return null;
    const v = (i: number) => new THREE.Vector3(p[3 * i], p[3 * i + 1], p[3 * i + 2]);
    const n = new THREE.Vector3().crossVectors(v(1).sub(v(0)), v(2).sub(v(0)));
    return n.lengthSq() > 0 ? n.normalize() : null;
  }

  wisMetingen() {
    this.vlakken.list.clear();
    this.lengtes.list.clear();
    for (const m of [...this.vlakMarkeringen.children]) {
      this.vlakMarkeringen.remove(m);
      (m as THREE.Mesh).geometry.dispose();
    }
  }

  /** Selecteer elementen op GlobalId (vanuit de modelboom). */
  async selecteer(guids: string[], toevoegen = false, inzoomen = false) {
    const map = await this.fragments.guidsToModelIdMap(guids);
    this.stil = true;
    try {
      if (!toevoegen) await this.highlighter.clear("select");
      if (Object.keys(map).length) await this.highlighter.highlightByID("select", map, !toevoegen, inzoomen);
      await this.fragments.core.update(true);
    } finally {
      this.stil = false;
    }
  }

  /** Alleen deze elementen tonen, de rest verbergen. */
  async toonAlleen(guids: string[]) {
    const map = await this.fragments.guidsToModelIdMap(guids);
    await this.components.get(OBC.Hider).isolate(map);
    await this.fragments.core.update(true);
  }

  /** Alle elementen weer tonen. */
  async toonAlles() {
    await this.components.get(OBC.Hider).set(true);
    await this.fragments.core.update(true);
  }

  /** GlobalIds van de zichtbare elementen (voor de tests). */
  async zichtbaar(): Promise<string[]> {
    const lijst = await this.components.get(OBC.Hider).getVisibilityMap(true);
    const map = Object.fromEntries(Object.entries(lijst).map(([m, ids]) => [m, new Set(ids)]));
    return this.fragments.modelIdMapToGuids(map);
  }

  async geselecteerd(): Promise<string[]> {
    return this.fragments.modelIdMapToGuids(this.highlighter.selection.select ?? {});
  }

  /** Kijk recht op de voorkant (−Y in IFC = +Z in three.js) van het hele model. */
  async kijkNaarVoorkant() {
    const box = await this.modelBox();
    if (!box) return;
    const midden = box.getCenter(new THREE.Vector3());
    const maat = box.getSize(new THREE.Vector3());
    const afstand = Math.max(maat.x, maat.y) * 1.6 + maat.z;
    await this.wereld.camera.controls.setLookAt(midden.x, midden.y, midden.z + afstand, midden.x, midden.y, midden.z, false);
    await this.fragments.core.update(true);
  }

  private async modelBox(): Promise<THREE.Box3 | null> {
    if (!this.model) return null;
    return new THREE.Box3().setFromObject(this.model.object);
  }

  /** Schermpunt (px t.o.v. de viewer) van een relatief punt in de omhullende doos van een element. */
  async schermpuntVan(guid: string, rel: [number, number, number]): Promise<{ x: number; y: number } | null> {
    const map = await this.fragments.guidsToModelIdMap([guid]);
    const boxes = await this.fragments.getBBoxes(map);
    if (!boxes.length) return null;
    const box = boxes[0];
    const p = new THREE.Vector3(
      box.min.x + rel[0] * (box.max.x - box.min.x),
      box.min.y + rel[1] * (box.max.y - box.min.y),
      box.min.z + rel[2] * (box.max.z - box.min.z),
    ).project(this.wereld.camera.three);
    const { clientWidth: w, clientHeight: h } = this.container;
    if (Math.abs(p.x) > 1 || Math.abs(p.y) > 1) return null;
    return { x: ((p.x + 1) / 2) * w, y: ((1 - p.y) / 2) * h };
  }
}
