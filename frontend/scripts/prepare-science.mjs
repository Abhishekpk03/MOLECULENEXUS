import { createRequire } from "node:module";
import { access, cp, mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

const require = createRequire(import.meta.url);
const root = path.resolve("public/vendor");
await mkdir(root, { recursive: true });
const status = {};
async function copyPackageFile(packageName, candidates, destination) {
  try {
    const entry = require.resolve(packageName);
    let packageRoot = path.dirname(entry);
    while (packageRoot !== path.dirname(packageRoot)) {
      try { const manifest = JSON.parse(await readFile(path.join(packageRoot, "package.json"), "utf8")); if (manifest.name === packageName) break; } catch {}
      packageRoot = path.dirname(packageRoot);
    }
    for (const candidate of candidates) {
      try { await access(path.join(packageRoot, candidate)); await cp(path.join(packageRoot, candidate), path.join(root, destination)); status[destination] = "CONNECTED"; return; } catch {}
    }
    status[destination] = "BLOCKED";
  } catch { status[destination] = "BLOCKED"; }
}
await copyPackageFile("3dmol", ["build/3Dmol-min.js", "build/3Dmol.js"], "3Dmol-min.js");
await copyPackageFile("@rdkit/rdkit", ["dist/RDKit_minimal.js", "RDKit_minimal.js"], "RDKit_minimal.js");
await copyPackageFile("@rdkit/rdkit", ["dist/RDKit_minimal.wasm", "RDKit_minimal.wasm"], "RDKit_minimal.wasm");
await copyPackageFile("smiles-drawer", ["dist/smiles-drawer.min.js", "dist/smiles-drawer.js"], "smiles-drawer.min.js");
await writeFile(path.join(root, "status.json"), JSON.stringify({ generated_at: new Date().toISOString(), assets: status }, null, 2));
const fonts = [
  ["@fontsource-variable/space-grotesk", "files/space-grotesk-latin-wght-normal.woff2", "space-grotesk.woff2", "Space Grotesk", "300 700"],
  ["@fontsource-variable/inter", "files/inter-latin-wght-normal.woff2", "inter.woff2", "Inter", "100 900"],
  ["@fontsource/ibm-plex-mono", "files/ibm-plex-mono-latin-400-normal.woff2", "ibm-plex-mono.woff2", "IBM Plex Mono", "400"],
];
await mkdir(path.resolve("public/fonts"), { recursive: true });
const fontFaces = [];
for (const [packageName, candidate, destination, family, weight] of fonts) {
  await copyPackageFile(packageName, [candidate], destination);
  if (status[destination] === "CONNECTED") {
    await cp(path.join(root, destination), path.resolve("public/fonts", destination));
    fontFaces.push(`@font-face { font-family: '${family}'; src: url('/fonts/${destination}') format('woff2'); font-weight: ${weight}; font-display: swap; }`);
  }
}
await writeFile(path.resolve("public/fonts/fonts.css"), fontFaces.join("\n"));
await writeFile(path.resolve("src/app/fonts.generated.css"), fontFaces.join("\n") || "/* Scientific font packages are unavailable in this offline build. */\n");
await writeFile(path.join(root, "status.json"), JSON.stringify({ generated_at: new Date().toISOString(), assets: status }, null, 2));
console.log(JSON.stringify(status));
if (process.env.MOLECULENS_FULL_STACK === "1" && Object.values(status).some(value => value !== "CONNECTED")) {
  throw new Error("The full scientific profile requires every browser and font asset. Inspect public/vendor/status.json for missing files.");
}
