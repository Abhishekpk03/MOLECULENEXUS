import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const rdkit = await require("@rdkit/rdkit")();
const version = `wasm-${rdkit.version()}`;
const engine = `RDKit WASM ${rdkit.version()}`;
const rules = JSON.parse(readFileSync(new URL("../../backend/app/science/reaction_templates.json", import.meta.url)));
const descriptorFields = {
  molecular_weight: ["amw", "g/mol"], logp: ["CrippenClogP", "log10 partition coefficient"], tpsa: ["tpsa", "Å²"],
  hbd: ["NumHBD", "count"], hba: ["NumHBA", "count"], rotatable_bonds: ["NumRotatableBonds", "count"],
  heavy_atoms: ["NumHeavyAtoms", "count"], rings: ["NumRings", "count"], fraction_csp3: ["FractionCSP3", "fraction"],
};

function profile(molecule) {
  const calculated = JSON.parse(molecule.get_descriptors());
  if (calculated.NumAtoms < 1 || calculated.NumAtoms > 1000)
    throw new Error("Molecular structures must have 1–1,000 atoms.");
  const descriptors = Object.fromEntries(Object.entries(descriptorFields).map(([name, [key, unit]]) => [name, { value: calculated[key], unit }]));
  if (Object.values(descriptors).some(item => !Number.isFinite(item.value)))
    throw new Error("The feature calculation did not produce finite descriptors.");
  const inchi = molecule.get_inchi();
  return { smiles: molecule.get_smiles(), inchi, inchikey: inchi ? rdkit.get_inchikey_for_inchi(inchi) : null,
    formula: inchi.match(/^InChI=[^/]+\/([^/]+)/)?.[1] || null, molecular_weight: descriptors.molecular_weight.value,
    descriptors, engine, validation_status: "chemical_identity_validated" };
}

function transformations(molecule, input) {
  if (!Object.hasOwn(rules, input.template))
    throw new Error("Choose a registered transformation.");
  const reaction = rdkit.get_rxn(rules[input.template][1]);
  const reactants = new rdkit.MolList();
  try {
    reactants.append(molecule);
    const outcomes = reaction.run_reactants(reactants, 32);
    try {
      const products = new Map();
      let rejected = 0;
      for (let index = 0; index < outcomes.size(); index += 1) {
        const outcome = outcomes.get(index);
        try {
          const candidates = [];
          for (let column = 0; column < outcome.size(); column += 1) {
            const raw = outcome.at(column);
            try {
              const clean = rdkit.get_mol(raw.get_smiles());
              if (!clean?.is_valid()) {
                clean?.delete();
                break;
              }
              try {
                candidates.push(profile(clean));
              } finally {
                clean.delete();
              }
            } finally {
              raw.delete();
            }
          }
          if (candidates.length !== outcome.size()) {
            rejected += 1;
            continue;
          }
          for (const candidate of candidates)
            if (candidate.smiles !== molecule.get_smiles())
              products.set(candidate.smiles, { smiles: candidate.smiles, profile: candidate, atom_mapping: [] });
        } finally {
          outcome.delete();
        }
      }
      return { products: [...products.values()], rejected };
    } finally {
      outcomes.delete();
    }
  } finally {
    reactants.delete();
    reaction.delete();
  }
}

function calculate(input) {
  if (typeof input.smiles !== "string" || !input.smiles || input.smiles.length > 5000 || /\s/.test(input.smiles))
    throw new Error("Provide one SMILES string with no whitespace.");
  const molecule = rdkit.get_mol(input.smiles);
  if (!molecule?.is_valid()) {
    molecule?.delete();
    throw new Error("RDKit could not parse the molecular structure.");
  }
  try {
    const result = { profile: profile(molecule), version };
    if (input.template !== undefined)
      Object.assign(result, transformations(molecule, input));
    if (input.fingerprint === true)
      result.on_bits = Array.from(molecule.get_morgan_fp(JSON.stringify({ radius: 2, nBits: 2048 }))).flatMap((bit, index) => bit === "1" ? [index] : []);
    if (input.files === true) {
      const block = molecule.get_molblock();
      result.files = { mol: block, sdf: block.trimEnd() + "\n$$$$\n", svg: molecule.get_svg(420, 280) };
    }
    if (typeof input.smarts === "string") {
      const query = input.smarts.length <= 5000 ? rdkit.get_qmol(input.smarts) : null;
      if (!query) throw new Error("Provide a valid SMARTS substructure.");
      try {
        result.match = Boolean(JSON.parse(molecule.get_substruct_match(query)).atoms?.length);
      } finally {
        query.delete();
      }
    }
    return result;
  } finally {
    molecule.delete();
  }
}

function send(response, status, payload) {
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(JSON.stringify(payload));
}

const server = createServer(async (request, response) => {
  if (request.method === "GET" && request.url === "/health")
    return send(response, 200, { version, engine });
  if (request.method !== "POST" || request.url !== "/v1/chemistry" || request.headers["content-type"] !== "application/json")
    return send(response, 404, { detail: "Choose a supported chemistry endpoint." });
  try {
    const chunks = [];
    let bytes = 0;
    for await (const chunk of request) {
      bytes += chunk.length;
      if (bytes > 32768)
        return send(response, 413, { detail: "The chemistry request exceeds 32 KiB." });
      chunks.push(chunk);
    }
    send(response, 200, calculate(JSON.parse(Buffer.concat(chunks).toString("utf-8"))));
  } catch (error) {
    send(response, 422, { detail: error instanceof Error ? error.message : "The RDKit operation failed." });
  }
});
const port = Number(process.env.NEXUS_WASM_PORT || 8010);
server.listen(port, "127.0.0.1", () => process.stdout.write(`${engine} available at http://127.0.0.1:${port}\n`));
