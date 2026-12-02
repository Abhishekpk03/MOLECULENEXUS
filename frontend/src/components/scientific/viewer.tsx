"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { Download, Focus, Layers3, Ruler } from "lucide-react";
import type { Atom, GraphicsEvidence, StructureResponse } from "@/lib/types";
import { number } from "@/lib/format";
import { Button, Notice } from "../ui/primitives";
type ViewerModel = {
  getID: () => number;
};
type Viewer = {
  addModel: (content: string, format: string) => ViewerModel;
  setStyle: (selection: Record<string, unknown>, style: Record<string, unknown>) => void;
  setClickable: (selection: Record<string, unknown>, clickable: boolean, callback: (atom: Atom) => void) => void;
  addSurface: (type: number, style: Record<string, unknown>, selection: Record<string, unknown>) => unknown;
  addLabel: (text: string, options: Record<string, unknown>) => unknown;
  removeAllLabels: () => void;
  addLine: (options: Record<string, unknown>) => void;
  removeAllShapes: () => void;
  zoomTo: (selection?: Record<string, unknown>) => void;
  zoom: (factor: number) => void;
  render: () => void;
  resize: () => void;
  clear: () => void;
  pngURI: () => string;
  getView: () => number[];
  setView: (view: number[]) => void;
};
type Library = {
  createViewer: (element: HTMLElement, options: Record<string, unknown>) => Viewer;
  SurfaceType: {
    VDW: number;
  };
};
declare global {
  interface Window {
    $3Dmol?: Library;
    initRDKitModule?: (options: Record<string, unknown>) => Promise<RDKitModule>;
    SmilesDrawer?: SmilesModule;
  }
}
type RDKitMolecule = {
  get_svg: (width: number, height: number) => string;
  delete: () => void;
  is_valid: () => boolean;
};
type RDKitModule = {
  get_mol: (smiles: string) => RDKitMolecule | null;
};
type SmilesModule = {
  Drawer: new (options: Record<string, unknown>) => {
    draw: (tree: unknown, element: HTMLCanvasElement, theme: string) => void;
  };
  parse: (smiles: string, success: (tree: unknown) => void, error: () => void) => void;
};
const scriptPromises = new Map<string, Promise<void>>();
let assetManifest: Promise<{
  assets: Record<string, string>;
}> | null = null;
async function loadScript(source: string) {
  if (!assetManifest)
    assetManifest = fetch("/vendor/status.json").then(response => response.json());
  const manifest = await assetManifest;
  if (manifest.assets[source.split("/").pop() || ""] !== "CONNECTED")
    throw new Error("Scientific runtime assets are unavailable.");
  if (!scriptPromises.has(source))
    scriptPromises.set(source, new Promise<void>((resolve, reject) => { const script = document.createElement("script"); script.src = source; script.async = true; script.onload = () => resolve(); script.onerror = () => reject(new Error("Scientific visualization runtime is unavailable.")); document.head.appendChild(script); }));
  return scriptPromises.get(source)!;
}
export function measurement(atoms: Atom[]): {
  value: number;
  unit: string;
} | null {
  if (atoms.length === 2)
    return { value: Math.hypot(atoms[1].x - atoms[0].x, atoms[1].y - atoms[0].y, atoms[1].z - atoms[0].z), unit: "Å" };
  if (atoms.length === 3) {
    const first = [atoms[0].x - atoms[1].x, atoms[0].y - atoms[1].y, atoms[0].z - atoms[1].z];
    const second = [atoms[2].x - atoms[1].x, atoms[2].y - atoms[1].y, atoms[2].z - atoms[1].z];
    const denominator = Math.hypot(...first) * Math.hypot(...second);
    if (!denominator)
      return null;
    const cosine = first.reduce((sum, value, index) => sum + value * second[index], 0) / denominator;
    return { value: Math.acos(Math.min(1, Math.max(-1, cosine))) * 180 / Math.PI, unit: "°" };
  }
  return null;
}
export function MolecularViewer({ structure, protein, mode = "ligand", height, onAtomSelect, graphics, requestedView }: {
  structure?: StructureResponse;
  protein?: StructureResponse;
  mode?: "ligand" | "protein" | "pocket";
  height?: number;
  onAtomSelect?: (atom: Atom) => void;
  graphics?: GraphicsEvidence;
  requestedView?: "3d" | "coordinates";
}) {
  const element = useRef<HTMLDivElement>(null), viewerRef = useRef<Viewer | null>(null);
  const [runtime, setRuntime] = useState("loading"), [style, setStyle] = useState("stick"), [surface, setSurface] = useState(false), [labels, setLabels] = useState(false), [measuring, setMeasuring] = useState(false), [selected, setSelected] = useState<Atom[]>([]), [coordinateView, setCoordinateView] = useState(false);
  const interaction = useRef({ measuring, onAtomSelect });
  useEffect(() => { interaction.current = { measuring, onAtomSelect }; }, [measuring, onAtomSelect]);
  const hasData = Boolean(structure?.content || protein?.content);
  const [overlayKind, setOverlayKind] = useState("none");
  const [contacts, setContacts] = useState(false);
  const matchingOverlays = useMemo(() => graphics?.overlays.filter(item => item.coordinate_sha256 === structure?.coordinate_sha256) || [], [graphics?.overlays, structure?.coordinate_sha256]);
  const matchingInteractions = useMemo(() => graphics?.interactions.filter(item => item.coordinate_sha256 === structure?.coordinate_sha256) || [], [graphics?.interactions, structure?.coordinate_sha256]);
  const overlay = matchingOverlays.find(item => item.kind === overlayKind);
  useEffect(() => {
    if (requestedView)
      setCoordinateView(requestedView === "coordinates");
  }, [requestedView]);
  useEffect(() => { setSelected([]); setMeasuring(false); }, [structure, protein]);
  useEffect(() => {
    let active = true;
    loadScript("/vendor/3Dmol-min.js").then(() => {
      if (active)
        setRuntime(window.$3Dmol ? "connected" : "unavailable");
    }).catch(() => {
      if (active)
        setRuntime("unavailable");
    });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (runtime !== "connected" || !element.current || !window.$3Dmol || !hasData || coordinateView)
      return;
    const oldView = viewerRef.current?.getView();
    viewerRef.current?.clear();
    element.current.innerHTML = "";
    let viewer: Viewer;
    try {
      viewer = window.$3Dmol.createViewer(element.current, { backgroundColor: "#F2F6FD", antialias: true });
    }
    catch {
      setRuntime("webgl_unavailable");
      return;
    }
    viewerRef.current = viewer;
    const proteinModel = protein?.content ? viewer.addModel(protein.content, protein.format || "pdb") : null;
    const ligandModel = structure?.content ? viewer.addModel(structure.content, structure.format || "sdf") : null;
    if (proteinModel)
      viewer.setStyle({ model: proteinModel.getID() }, { cartoon: { color: "#B89CFF", opacity: .85 } });
    if (proteinModel)
      viewer.setStyle({
        model: proteinModel.getID(), hetflag: true, not: { resn: "HOH" }
      }, { stick: { radius: .18, colorscheme: "Jmol" } });
    if (ligandModel)
      viewer.setStyle({ model: ligandModel.getID() }, style === "sphere" ? { sphere: { scale: .65, colorscheme: "Jmol" } } : style === "line" ? { line: { colorscheme: "Jmol" } } : { stick: { radius: .18, colorscheme: "Jmol" }, sphere: { scale: .23, colorscheme: "Jmol" } });
    if (ligandModel && overlay) {
      const values = Object.values(overlay.values);
      const low = Math.min(...values), high = Math.max(...values);
      Object.entries(overlay.values).forEach(([atomIndex, value]) => {
        const scale = high === low ? .5 : (value - low) / (high - low);
        const lowColor = [93, 206, 162], highColor = [240, 119, 120];
        const color = "#" + lowColor.map((channel, index) => Math.round(channel + (highColor[index] - channel) * scale).toString(16).padStart(2, "0")).join("");
        viewer.setStyle({ model: ligandModel.getID(), index: Number(atomIndex) - 1 }, { stick: { radius: .19, color }, sphere: { scale: .25, color } });
      });
    }
    if (contacts && proteinModel && graphics) {
      matchingInteractions.forEach(contact => {
        viewer.addLine({
          start: contact.start, end: contact.end, color: contact.kind === "hydrogen_bond" ? "#70E6E2" : "#F2B45E", dashed: true
        });
        viewer.addLabel(`${contact.kind.replaceAll("_", " ")} · ${contact.distance.toFixed(2)} Å`, {
          position: contact.start, fontSize: 11, backgroundColor: "#171C26", backgroundOpacity: .8
        });
      });
    }
    if (mode === "pocket" && proteinModel && ligandModel)
      viewer.setStyle({ model: proteinModel.getID(), within: { distance: 6, sel: { model: ligandModel.getID() } } }, { stick: { radius: .12, color: "#B89CFF" } });
    if (mode === "pocket" && proteinModel && !ligandModel)
      viewer.setStyle({
        model: proteinModel.getID(), within: {
          distance: 6, sel: {
            model: proteinModel.getID(), hetflag: true, not: { resn: "HOH" }
          }
        }
      }, { stick: { radius: .12, color: "#B89CFF" } });
    if (surface) {
      const selection = proteinModel ? (ligandModel ? { model: proteinModel.getID(), within: { distance: 6, sel: { model: ligandModel.getID() } } } : { model: proteinModel.getID() }) : { model: ligandModel?.getID() };
      viewer.addSurface(window.$3Dmol.SurfaceType.VDW, { opacity: .2, color: "#70E6E2" }, selection);
    }
    viewer.setClickable({}, true, atom => {
      interaction.current.onAtomSelect?.(atom);
      if (interaction.current.measuring)
        setSelected(previous => previous.length >= 3 ? [atom] : [...previous, atom]);
      else {
        viewer.removeAllLabels();
        viewer.addLabel(atom.residue ? `${atom.residue} ${atom.resi} · ${atom.name}` : `${atom.element} ${atom.serial || atom.index || ""}`, {
          position: atom, backgroundColor: "#171C26", fontColor: "#F4F1EA", fontSize: 13
        });
        viewer.render();
      }
    });
    if (labels && protein?.coordinates)
      protein.coordinates.atoms.filter(atom => atom.name === "CA").slice(0, 120).forEach(atom => viewer.addLabel(`${atom.residue} ${atom.resi}`, {
        position: atom, backgroundOpacity: .6, fontSize: 10
      }));
    if (oldView)
      viewer.setView(oldView);
    else
      viewer.zoomTo(mode === "pocket" && proteinModel ? {
        model: proteinModel.getID(), hetflag: true, not: { resn: "HOH" }
      } : undefined);
    viewer.render();
    const observer = new ResizeObserver(() => { viewer.resize(); viewer.render(); });
    observer.observe(element.current);
    return () => { observer.disconnect(); viewer.clear(); };
  }, [runtime, structure, protein, style, surface, labels, mode, coordinateView, hasData, overlay, contacts, graphics, matchingInteractions]);
  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || !measuring)
      return;
    viewer.removeAllShapes();
    viewer.removeAllLabels();
    selected.forEach((atom, index) => viewer.addLabel(`${index + 1} · ${atom.element}`, {
      position: atom, backgroundColor: "#171C26", fontSize: 12
    }));
    for (let index = 1; index < selected.length; index++)
      viewer.addLine({
        start: selected[index - 1], end: selected[index], color: "#70E6E2", dashed: true
      });
    viewer.render();
  }, [selected, measuring]);
  const result = measurement(selected), coordinates = structure?.coordinates || protein?.coordinates;
  function exportImage() {
    const image = viewerRef.current?.pngURI();
    if (!image)
      return;
    const anchor = document.createElement("a");
    anchor.href = image;
    anchor.download = "moleculens-view.png";
    anchor.click();
  }
  const ready = runtime === "connected" && hasData && !coordinateView;
  return <div className="viewer-container" style={height ? { minHeight: height, height } : undefined}>

    <div className="viewer-toolbar">

      <label>

        <span className="sr-only">

          {"Molecular representation"}

        </span>

        <select value={style} onChange={event => setStyle(event.target.value)} disabled={!ready}>

          <option value="stick">

            {"Ball & stick"}

          </option>

          <option value="sphere">

            {"Space filling"}

          </option>

          <option value="line">

            {"Bond lines"}

          </option>

        </select>

      </label>

      <label>
        <span className="sr-only">
          {"Per-atom scientific overlay"}
        </span>
        <select value={overlayKind} onChange={event => setOverlayKind(event.target.value)} disabled={!ready || !matchingOverlays.length}>
          <option value="none">
            {"No per-atom overlay"}
          </option>
          {matchingOverlays.map(item => <option key={item.kind + item.job_id} value={item.kind}>
            {item.kind.replaceAll("_", " ")}
            {" ? "}
            {item.unit}
          </option>)}
        </select>
      </label>

      <Button variant="secondary" disabled={!ready || !protein || !matchingInteractions.length} onClick={() => setContacts(value => !value)} aria-pressed={contacts}>
        {"H-bonds & hydrophobic contacts"}
      </Button>

      <Button variant="secondary" disabled={!ready} onClick={() => setSurface(previous => !previous)} aria-pressed={surface}>

        <Layers3 size={14} />

        {"Surface"}

      </Button>

      <Button variant="secondary" disabled={!ready} onClick={() => setLabels(previous => !previous)} aria-pressed={labels}>

        {"Residue labels"}

      </Button>

      <Button variant="secondary" disabled={!ready} onClick={() => { setMeasuring(previous => !previous); setSelected([]); }} aria-pressed={measuring}>

        <Ruler size={14} />

        {"Measure"}

      </Button>

      <Button variant="secondary" disabled={!ready} onClick={() => { viewerRef.current?.zoomTo(); viewerRef.current?.render(); }} aria-label="Reset molecular view">

        <Focus size={14} />

      </Button>

      <Button variant="secondary" disabled={!ready} onClick={exportImage} aria-label="Export molecular view as PNG">

        <Download size={14} />

      </Button>

      {coordinates && <Button variant="secondary" onClick={() => setCoordinateView(previous => !previous)}>

        {coordinateView ? "3D view" : "Coordinates"}

      </Button>}

      {measuring && <span className="measurement-result">

        {result ? `${number(result.value)} ${result.unit}` : "Select two atoms for distance or three for angle"}

      </span>}

    </div>

    <div ref={element} className="viewer-canvas" />

    {coordinateView && coordinates ? <div className="coordinate-table">

      <Notice tone="lilac">

        {"Atomic coordinates from the registered file. Source validation is recorded separately."}

      </Notice>

      <div className="data-table-wrap">

        <table className="data-table">

          <thead>

            <tr>

              <th>

                {"Atom"}

              </th>

              <th>

                {"Element"}

              </th>

              <th>

                {"x (Å)"}

              </th>

              <th>

                {"y (Å)"}

              </th>

              <th>

                {"z (Å)"}

              </th>

            </tr>

          </thead>

          <tbody>

            {coordinates.atoms.slice(0, 300).map((atom, index) => <tr key={index}>

              <td>

                {atom.name || atom.index || index + 1}

              </td>

              <td>

                {atom.element}

              </td>

              <td className="mono">

                {number(atom.x, 3)}

              </td>

              <td className="mono">

                {number(atom.y, 3)}

              </td>

              <td className="mono">

                {number(atom.z, 3)}

              </td>

            </tr>)}

          </tbody>

        </table>

      </div>

      {coordinates.atoms.length > 300 && <p className="muted text-xs">

        {"Showing the first 300 atoms. Export the file for all coordinates."}

      </p>}

    </div>
      : !ready && <div className="viewer-empty" style={height ? { minHeight: height } : undefined}>

        <h2>

          {!hasData ? "Real molecular coordinates required" : runtime === "loading" ? "Loading scientific viewer" : "3D visualization runtime unavailable"}

        </h2>

        <p>

          {!hasData ? structure?.message || protein?.message || "Import an SDF, MOL or PDB file to inspect the structure. Verified source files preserve their original coordinates." : "Install 3Dmol.js and prepare the local scientific assets to enable WebGL visualization. The atomic-coordinate table is available."}

        </p>

        {coordinates && <Button variant="secondary" onClick={() => setCoordinateView(true)}>

          {"Inspect "}

          {coordinates.atom_count}

          {" real atoms"}

        </Button>}

        <p className="mono">

          {"3Dmol.js · source-linked atomic geometry"}

        </p>

      </div>}

    {overlay && <div className="measurement-result overlay-legend">
      {overlay.kind.replaceAll("_", " ")}
      {" ? "}
      {number(Math.min(...Object.values(overlay.values)))}
      {"?"}
      {number(Math.max(...Object.values(overlay.values)))}
      {"  "}
      {overlay.unit}
      <br />
      {overlay.method}
      {" ? computational annotation"}
    </div>}

    <div className="viewer-bottom">

      <span>

        {hasData ? `${coordinates?.atom_count || 0} atoms · ${structure?.method || (protein ? "Protein source coordinates" : "Uploaded coordinates")}` : "No coordinate file imported"}

      </span>

      <span>

        {structure?.is_docking_pose ? "Uploaded docking pose · inspect provenance" : "Conformer or source coordinates · docking unassessed"}

      </span>

    </div>

  </div>;
}
let rdkitPromise: Promise<RDKitModule> | null = null;
export function SmilesPreview({ smiles }: {
  smiles: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [svg, setSvg] = useState(""), [status, setStatus] = useState("loading");
  useEffect(() => {
    let cancelled = false;
    async function draw() {
      try {
        if (!rdkitPromise)
          rdkitPromise = loadScript("/vendor/RDKit_minimal.js").then(() => {
            if (!window.initRDKitModule)
              throw new Error("RDKit WASM unavailable");
            return window.initRDKitModule({ locateFile: (file: string) => `/vendor/${file}` });
          });
        const rdkit = await rdkitPromise;
        const molecule = rdkit.get_mol(smiles);
        if (!molecule || !molecule.is_valid()) {
          molecule?.delete();
          throw new Error("Invalid chemical structure");
        }
        const output = molecule.get_svg(260, 160);
        molecule.delete();
        if (!cancelled) {
          setSvg(output);
          setStatus("connected");
        }
      }
      catch {
        try {
          await loadScript("/vendor/smiles-drawer.min.js");
          if (!window.SmilesDrawer || !canvas.current)
            throw new Error("2D runtime unavailable");
          const drawer = new window.SmilesDrawer.Drawer({ width: 260, height: 160 });
          window.SmilesDrawer.parse(smiles, tree => {
            if (!cancelled && canvas.current) {
              drawer.draw(tree, canvas.current, "light");
              setStatus("connected");
            }
          }, () => {
            if (!cancelled)
              setStatus("unavailable");
          });
        }
        catch {
          if (!cancelled)
            setStatus("unavailable");
        }
      }
    }
    void draw();
    return () => { cancelled = true; };
  }, [smiles]);
  return <div className={`molecular-preview ${status === "unavailable" ? "molecular-preview-empty" : ""}`}>

    {svg ? <div className="rdkit-svg" role="img" aria-label={`Chemical structure for ${smiles}`} dangerouslySetInnerHTML={{ __html: svg }} />
      : <canvas ref={canvas} width={260} height={160} style={{ display: status === "connected" ? "block" : "none", maxWidth: "100%" }} aria-label={`2D chemical structure for ${smiles}`} />}

    {status !== "connected" && <span>

      {status === "loading" ? "Loading chemical renderer" : "2D renderer unavailable"}

    </span>}

  </div>;
}
