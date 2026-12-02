import math
import time
from functools import lru_cache
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException
from ..config import get_settings


try:
    from rdkit import Chem, rdBase
    from rdkit.Chem import AllChem, Crippen, Descriptors, Draw, Lipinski, rdFingerprintGenerator, rdMolDescriptors
    from rdkit.Chem.Scaffolds import MurckoScaffold
except (ImportError, OSError) as error:
    RDKIT_VERSION = None
    RDKIT_STATUS = "RDKit is not installed." if getattr(error, "name", None) == "rdkit" else f"RDKit could not load: {error}"
else:
    RDKIT_VERSION = rdBase.rdkitVersion
    RDKIT_STATUS = f"RDKit {RDKIT_VERSION} loaded."

RDKIT_AVAILABLE = RDKIT_VERSION is not None
WASM_CLIENT = httpx.Client(timeout=10, trust_env=False)


def wasm_url() -> str:
    url = get_settings().rdkit_wasm_url.rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"} and not parsed.username and not parsed.path and not parsed.query and not parsed.fragment:
        return url
    return ""


@lru_cache(maxsize=8)
def wasm_health(url: str, window: int) -> str | None:
    try:
        response = WASM_CLIENT.get(f"{url}/health", timeout=2)
        response.raise_for_status()
        version = response.json().get("version")
        return version if isinstance(version, str) and version.startswith("wasm-") else None
    except (httpx.HTTPError, ValueError):
        return None


def feature_version() -> str | None:
    if RDKIT_AVAILABLE:
        return RDKIT_VERSION
    url = wasm_url()
    return wasm_health(url, int(time.monotonic() / 5)) if url else None


def wasm_calculate(smiles: str, **options) -> dict:
    url = wasm_url()
    if not url:
        raise HTTPException(503, RDKIT_STATUS)
    try:
        response = WASM_CLIENT.post(f"{url}/v1/chemistry", json={"smiles": smiles, **options})
        if response.status_code == 422:
            raise HTTPException(422, response.json().get("detail") or "RDKit rejected the molecular input.")
        response.raise_for_status()
        result = response.json()
        if result.get("version") != feature_version():
            raise ValueError("The version returned by the chemistry engine changed.")
        return result
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(503, "The local RDKit WASM worker is unavailable.") from error


def require_rdkit() -> None:
    if not RDKIT_AVAILABLE:
        raise HTTPException(503, RDKIT_STATUS)


def profile_smiles(smiles: str) -> dict:
    if not smiles or len(smiles) > 5000 or any(char.isspace() for char in smiles):
        raise HTTPException(422, "Provide one SMILES string with no whitespace.")
    if not RDKIT_AVAILABLE:
        if feature_version():
            return wasm_calculate(smiles)["profile"]
        return {"smiles": smiles, "validation_status": "awaiting_structure_validation", "descriptors": {}, "engine": None}
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None or molecule.GetNumAtoms() == 0:
        raise HTTPException(422, "RDKit could not parse this chemical structure.")
    if molecule.GetNumAtoms() > 1000:
        raise HTTPException(422, "The molecular structure exceeds the 1,000-atom processing limit.")
    descriptors = {
        "molecular_weight": {"value": Descriptors.MolWt(molecule), "unit": "g/mol"},
        "logp": {"value": Crippen.MolLogP(molecule), "unit": "log10 partition coefficient"},
        "tpsa": {"value": rdMolDescriptors.CalcTPSA(molecule), "unit": "Å²"},
        "hbd": {"value": Lipinski.NumHDonors(molecule), "unit": "count"},
        "hba": {"value": Lipinski.NumHAcceptors(molecule), "unit": "count"},
        "rotatable_bonds": {"value": Lipinski.NumRotatableBonds(molecule), "unit": "count"},
        "heavy_atoms": {"value": molecule.GetNumHeavyAtoms(), "unit": "count"},
        "rings": {"value": rdMolDescriptors.CalcNumRings(molecule), "unit": "count"},
        "fraction_csp3": {"value": rdMolDescriptors.CalcFractionCSP3(molecule), "unit": "fraction"},
    }
    return {
        "smiles": Chem.MolToSmiles(molecule, isomericSmiles=True),
        "inchikey": Chem.MolToInchiKey(molecule), "formula": rdMolDescriptors.CalcMolFormula(molecule),
        "molecular_weight": descriptors["molecular_weight"]["value"],
        "scaffold": MurckoScaffold.MurckoScaffoldSmiles(mol=molecule),
        "descriptors": descriptors, "validation_status": "chemical_identity_validated", "engine": f"RDKit {RDKIT_VERSION}",
    }


def chemical_files(smiles: str, conformer: bool = False, seed: int = 61453) -> dict[str, bytes]:
    if not RDKIT_AVAILABLE and not conformer and feature_version():
        return {extension: data.encode() for extension, data in wasm_calculate(smiles, files=True)["files"].items()}
    require_rdkit()
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise HTTPException(422, "Invalid chemical structure.")
    AllChem.Compute2DCoords(molecule)
    drawer = Draw.MolDraw2DSVG(420, 280)
    drawer.DrawMolecule(molecule)
    drawer.FinishDrawing()
    files = {"svg": drawer.GetDrawingText().encode(), "mol": Chem.MolToMolBlock(molecule).encode()}
    if conformer:
        molecule = Chem.AddHs(molecule)
        parameters = AllChem.ETKDGv3()
        parameters.randomSeed = seed
        if AllChem.EmbedMolecule(molecule, parameters) != 0:
            raise HTTPException(422, "RDKit conformer embedding failed for this structure.")
        if AllChem.MMFFHasAllMoleculeParams(molecule):
            AllChem.MMFFOptimizeMolecule(molecule, maxIters=500)
        else:
            AllChem.UFFOptimizeMolecule(molecule, maxIters=500)
    files["sdf"] = (Chem.MolToMolBlock(molecule) + "\n$$$$\n").encode()
    return files


def parse_mol_coordinates(content: str) -> dict:
    lines = content.splitlines()
    if len(lines) < 5 or "V2000" not in lines[3]:
        if RDKIT_AVAILABLE:
            molecule = Chem.MolFromMolBlock(content, sanitize=True, removeHs=False)
            if molecule is None:
                raise HTTPException(422, "The MOL record is invalid.")
            return parse_mol_coordinates(Chem.MolToMolBlock(molecule, forceV3000=False))
        raise HTTPException(422, "Offline molecular parsing supports V2000 MOL/SDF. V3000 requires RDKit.")
    try:
        atom_count, bond_count = int(lines[3][:3]), int(lines[3][3:6])
        if atom_count < 1 or atom_count > 1000 or bond_count < 0 or bond_count > 4000:
            raise ValueError("Molecular count limit")
        if len(lines) < 4 + atom_count + bond_count:
            raise ValueError("Truncated molecular file")
        atoms = []
        for index, line in enumerate(lines[4:4 + atom_count]):
            x, y, z = float(line[0:10]), float(line[10:20]), float(line[20:30])
            element = line[31:34].strip()
            if not all(math.isfinite(value) for value in (x, y, z)) or not element or len(element) > 3:
                raise ValueError("Invalid atom")
            atoms.append({"index": index + 1, "element": element, "x": x, "y": y, "z": z})
        bonds = []
        for line in lines[4 + atom_count:4 + atom_count + bond_count]:
            start, end, order = int(line[:3]), int(line[3:6]), int(line[6:9])
            if start < 1 or end < 1 or start > atom_count or end > atom_count or start == end or order not in {1, 2, 3, 4}:
                raise ValueError("Invalid bond")
            bonds.append({"start": start, "end": end, "order": order})
        if not any(line.startswith("M  END") for line in lines[4 + atom_count + bond_count:]):
            raise ValueError("Missing molecular end marker")
    except (ValueError, IndexError) as error:
        raise HTTPException(422, f"Invalid molecular file. {error}") from error
    return {"atoms": atoms, "bonds": bonds, "atom_count": atom_count, "bond_count": bond_count,
            "dimension": "3D" if any(abs(atom["z"]) > 1e-6 for atom in atoms) or "3D" in lines[1] else "2D"}


def parse_pdb(content: str) -> dict:
    atoms, chains = [], set()
    try:
        for line in content.splitlines():
            if not line.startswith(("ATOM  ", "HETATM")):
                continue
            if len(atoms) >= 150000:
                raise ValueError("Protein exceeds the 150,000-atom limit")
            x, y, z = float(line[30:38]), float(line[38:46]), float(line[46:54])
            if not all(math.isfinite(value) for value in (x, y, z)):
                raise ValueError("Non-finite coordinate")
            chain = line[21:22].strip() or "_"
            chains.add(chain)
            atoms.append({"serial": int(line[6:11]), "name": line[12:16].strip(), "residue": line[17:20].strip(),
                          "chain": chain, "resi": int(line[22:26]), "x": x, "y": y, "z": z,
                          "hetero": line.startswith("HETATM"), "insertion": line[26:27].strip(), "altloc": line[16:17].strip(),
                          "element": line[76:78].strip() if len(line) >= 78 else line[12:16].strip()[0]})
    except (ValueError, IndexError) as error:
        raise HTTPException(422, f"Invalid PDB coordinates. {error}") from error
    if not atoms:
        raise HTTPException(422, "The PDB file contains no atomic coordinates.")
    return {"atoms": atoms, "chain_ids": sorted(chains), "atom_count": len(atoms)}


def fingerprint(smiles: str):
    require_rdkit()
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise HTTPException(422, "Invalid fingerprint input.")
    return rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048).GetFingerprint(molecule)


def similarity(smiles_a: str, smiles_b: str) -> float:
    if not RDKIT_AVAILABLE and feature_version():
        first, second = (set(morgan_bits(smiles)) for smiles in (smiles_a, smiles_b))
        return len(first & second) / len(first | second) if first or second else 0.0
    require_rdkit()
    from rdkit import DataStructs
    return DataStructs.TanimotoSimilarity(fingerprint(smiles_a), fingerprint(smiles_b))


def substructure(smiles: str, query: str) -> bool:
    if not RDKIT_AVAILABLE and feature_version():
        return wasm_calculate(smiles, smarts=query)["match"]
    require_rdkit()
    pattern = Chem.MolFromSmarts(query)
    if pattern is None:
        raise HTTPException(422, "The substructure SMARTS is invalid.")
    molecule = Chem.MolFromSmiles(smiles)
    return bool(molecule and molecule.HasSubstructMatch(pattern))


def morgan_bits(smiles: str) -> list[int]:
    return list(fingerprint(smiles).GetOnBits()) if RDKIT_AVAILABLE else wasm_calculate(smiles, fingerprint=True)["on_bits"]


def morgan_bitset(smiles: str) -> int:
    return sum(1 << bit for bit in morgan_bits(smiles))


def tanimoto(first: int, second: int) -> float:
    union = (first | second).bit_count()
    return (first & second).bit_count() / union if union else 0.0
