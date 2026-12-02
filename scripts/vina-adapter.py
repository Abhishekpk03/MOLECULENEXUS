"""Reference AutoDock Vina HTTP adapter implementing the MolecuLens Nexus external docking contract.

Run on a Linux/Docker host with `fastapi`, `uvicorn`, `rdkit`, `meeko`, and `vina` (CLI or Python package) installed:
    NEXUS_VINA_VERSION=vina-1.2.5 uvicorn scripts.vina-adapter:app --host 0.0.0.0 --port 8020
Then set NEXUS_SCIENTIFIC_ADAPTER_URL=http://<host>:8020 on the Nexus backend.
"""
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="MolecuLens Nexus AutoDock Vina Adapter")
ADAPTER_KEY = os.environ.get("NEXUS_SCIENTIFIC_ADAPTER_KEY", "")
VINA_VERSION = os.environ.get("NEXUS_VINA_VERSION", "vina-1.2.5")


class DockingPayload(BaseModel):
    input: dict
    parameters: dict = {}


def _check_auth(authorization: str | None):
    if ADAPTER_KEY and authorization != f"Bearer {ADAPTER_KEY}":
        raise HTTPException(401, "Invalid adapter bearer token.")


def _dependencies_ready() -> tuple[bool, str | None]:
    vina_bin = shutil.which("vina")
    try:
        from rdkit import Chem  # noqa: F401
        import meeko  # noqa: F401
    except ImportError:
        return False, "rdkit and meeko packages are required on the docking host."
    if not vina_bin:
        return False, "AutoDock Vina (`vina`) binary was not found on PATH."
    return True, None


@app.get("/v1/health")
def health(authorization: str | None = Header(default=None)):
    _check_auth(authorization)
    ready, detail = _dependencies_ready()
    return {
        "models": [{"service": "docking", "version": VINA_VERSION, "status": "ready" if ready else "unavailable"}],
        "detail": detail,
    }


@app.post("/v1/docking")
def dock(body: DockingPayload, authorization: str | None = Header(default=None)):
    _check_auth(authorization)
    ready, detail = _dependencies_ready()
    if not ready:
        return {"status": "unavailable", "service": "docking", "message": detail, "predictions": [], "data": {}}

    from rdkit import Chem
    from rdkit.Chem import AllChem
    from meeko import MoleculePreparation, PDBQTWriterLegacy

    smiles = body.input.get("smiles")
    receptor_pdb = body.input.get("receptor_pdb") or body.parameters.get("receptor_pdb")
    pocket = body.input.get("pocket") or body.parameters.get("pocket") or {}
    center = pocket.get("center")
    if not smiles or not receptor_pdb or not isinstance(center, list) or len(center) != 3:
        raise HTTPException(422, "Docking requires validated SMILES, receptor PDB text, and a 3D pocket center.")

    box_size = body.parameters.get("box_size", [20.0, 20.0, 20.0])
    exhaustiveness = int(body.parameters.get("exhaustiveness", 8))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
        if mol is None or AllChem.EmbedMolecule(mol, AllChem.ETKDGv3()) != 0:
            raise HTTPException(422, "3D ligand conformer embedding failed.")
        AllChem.MMFFOptimizeMolecule(mol)
        prep = MoleculePreparation()
        mol_setups = prep.prepare(mol)
        lig_pdbqt, is_ok, err = PDBQTWriterLegacy.write_string(mol_setups[0])
        if not is_ok:
            raise HTTPException(422, f"Meeko ligand preparation failed: {err}")
        lig_path = tmp / "ligand.pdbqt"
        lig_path.write_text(lig_pdbqt, encoding="utf-8")

        rec_pdb = tmp / "receptor.pdb"
        rec_pdb.write_text(receptor_pdb, encoding="utf-8")
        rec_pdbqt = tmp / "receptor.pdbqt"
        if shutil.which("obabel"):
            subprocess.run(["obabel", str(rec_pdb), "-xr", "-O", str(rec_pdbqt)], check=True, capture_output=True)
        else:
            rec_pdbqt.write_text(receptor_pdb, encoding="utf-8")

        out_pdbqt = tmp / "out.pdbqt"
        proc = subprocess.run(
            [
                "vina", "--receptor", str(rec_pdbqt), "--ligand", str(lig_path),
                "--center_x", str(center[0]), "--center_y", str(center[1]), "--center_z", str(center[2]),
                "--size_x", str(box_size[0]), "--size_y", str(box_size[1]), "--size_z", str(box_size[2]),
                "--exhaustiveness", str(exhaustiveness), "--out", str(out_pdbqt),
            ],
            capture_output=True, text=True, check=True,
        )
        affinity = None
        for line in proc.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "1":
                affinity = float(parts[1])
                break
        if affinity is None:
            raise HTTPException(502, "AutoDock Vina did not report a top-ranked affinity.")

        return {
            "status": "completed",
            "service": "docking",
            "message": "AutoDock Vina docking completed.",
            "data": {"pose_pdbqt": out_pdbqt.read_text(encoding="utf-8"), "exhaustiveness": exhaustiveness, "box_size": box_size},
            "predictions": [{
                "property": "vina_affinity",
                "value": affinity,
                "unit": "kcal/mol",
                "model_name": "AutoDock Vina",
                "model_version": VINA_VERSION,
                "ood_status": "in_domain",
                "calibration_status": "unassessed",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "recommended_action": "Inspect predicted pose against reference pocket residues.",
                "explanation": f"Top Vina binding mode at pocket center {center}.",
                "status": "completed",
                "validation_status": "computational_prediction",
            }],
        }
