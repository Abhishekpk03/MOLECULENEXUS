"""Check live sources and RDKit jobs using a disposable, isolated research database."""
import argparse
import csv
import hashlib
import io
import json
import logging
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx


ROOT = Path(__file__).resolve().parents[1]
ESOL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv"
DOI = "https://doi.org/10.1021/ci034243x"


def measured_csv() -> tuple[bytes, str]:
    response = httpx.get(ESOL, timeout=20)
    response.raise_for_status()
    source = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("smiles", "property", "value", "unit", "source_identifier", "observed_on", "evidence_kind"))
    for row in source:
        writer.writerow((row["smiles"], "logS", row["measured log solubility in mols per litre"], "log10 mol/L",
                         row["Compound ID"], "", "published_experiment"))
    return output.getvalue().encode(), hashlib.sha256(response.content).hexdigest()


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--wasm-url", default="http://127.0.0.1:8010")
    options = arguments.parse_args()
    runtime = ROOT / "runtime" / "transformation-qa"
    root = runtime / f"science-{uuid4().hex[:12]}"
    root.mkdir(parents=True)
    os.environ.update(NEXUS_DATABASE_URL=f"sqlite:///{(root / 'science.db').as_posix()}",
                      NEXUS_STORAGE_PATH=str(root / "objects"), NEXUS_ENVIRONMENT="development",
                      NEXUS_BOOTSTRAP_EMAIL="science-test@nexus.local", NEXUS_BOOTSTRAP_PASSWORD=uuid4().hex,
                      NEXUS_SEED_BENCHMARK="false", NEXUS_EMBEDDED_WORKER="false",
                      NEXUS_ENABLE_PUBLIC_DOWNLOADS="true", NEXUS_RDKIT_WASM_URL=options.wasm_url)
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.database import SessionLocal
    from app.jobs import claim_job, run_claimed
    from app.main import app
    from app.models import Job
    logging.getLogger("httpx").setLevel(logging.WARNING)

    with TestClient(app) as client:
        def request(method, path, **kwargs):
            result = client.request(method, "/api/v1" + path, **kwargs)
            if not result.is_success:
                raise RuntimeError(f"{method} {path} returned {result.status_code}. {result.text[:400]}")
            return result.json()

        def run(body):
            job = request("POST", "/jobs", json=body)
            with SessionLocal() as db:
                assert claim_job(db, "public-science-verification") == job["id"]
            run_claimed(job["id"], "public-science-verification")
            with SessionLocal() as db:
                job = db.get(Job, job["id"])
                if job.status != "completed" or not job.output or job.output["status"] != "completed":
                    raise RuntimeError(f"{job.kind} did not complete. {job.error or job.output}")
                return job.id, job.output

        request("POST", "/auth/login", json={"email": os.environ["NEXUS_BOOTSTRAP_EMAIL"], "password": os.environ["NEXUS_BOOTSTRAP_PASSWORD"]})
        client.headers["X-Nexus-CSRF"] = client.cookies["nexus_csrf"]
        project_id = request("POST", "/projects", json={"name": "Public runtime verification"})["id"]
        engine = request("GET", "/capabilities")["chemistry_engine_version"]
        assert engine
        ethanol = request("POST", "/discovery/compounds", json={"project_id": project_id, "source": "PubChem", "identifier": "702"})["molecule"]
        target_data = request("POST", "/discovery/targets", json={"project_id": project_id, "accession": "P00533"})
        target = target_data["target"]
        protein = request("POST", f"/targets/{target['id']}/public-structure", json={"source": "pdb", "identifier": "1M17", "format": "cif"})
        structure = request("GET", f"/proteins/{protein['id']}/structure")
        bound = max(structure["summary"]["ligands"], key=lambda item: item["heavy_atoms"])
        pocket = request("POST", f"/proteins/{protein['id']}/pockets", json={
            "chain": bound["chain"], "residue_number": bound["residue_number"], "insertion": bound["insertion"], "ligand_name": bound["name"]})
        ester = request("POST", "/molecules", json={"project_id": project_id, "name": "Ethyl acetate", "smiles": "CCOC(C)=O"})
        reaction_id, reaction = run({"project_id": project_id, "molecule_id": ester["id"], "kind": "structure_transform",
                                     "parameters": {"template": "ester_hydrolysis"}})
        index = next(i for i, result in enumerate(reaction["data"]["products"]) if result["smiles"] == "CC(=O)O")
        product = request("POST", f"/virtual-chemistry/{reaction_id}/products/{index}", json={"confirmed": True, "name": "Derived acetic acid"})
        _, descriptor = run({"project_id": project_id, "molecule_id": product["id"], "kind": "descriptors"})
        assert descriptor["predictions"][0]["validation_status"] == "computational_calculation"
        print(f"{engine}: compound resolution, FASTA, mmCIF and template product all verified.", flush=True)

        observations, source_hash = measured_csv()
        release = request("POST", "/datasets/import",
                          data={"project_id": project_id, "name": "Delaney ESOL", "version": source_hash[:16],
                                "source_url": DOI, "license": "Public dataset reference for local verification. Retain original source terms.",
                                "split_method": "identity"},
                          files={"file": ("esol-measurements.csv", observations, "text/csv")})
        print(f"Imported {release['record_count']} distinct source observation rows.", flush=True)
        _, training = run({"project_id": project_id, "kind": "train_baselines", "parameters": {
            "dataset_id": release["id"], "service": "solubility", "property": "logS", "unit": "log10 mol/L"}})
        _, predicted = run({"project_id": project_id, "molecule_id": ethanol["id"], "kind": "solubility"})
        assert predicted["data"]["executed_model_version_id"]
        assert len(training["data"]["models"]) >= 2
        report = {"chemistry_engine": engine, "pubchem_cid": ethanol["pubchem_cid"], "uniprot_accession": target["uniprot_id"],
                  "sequence_length": target_data["sequence"]["length"], "pdb": protein["pdb_id"], "coordinate_atoms": protein["atom_count"],
                  "coordinate_parser": structure["summary"]["parser"], "pocket_residues": len(pocket["residues"]),
                  "reaction_product": "CC(=O)O", "derived_descriptor_count": len(descriptor["predictions"]),
                  "training_source": DOI, "source_sha256": source_hash, "split": release["artifact"]["split"],
                  "models": training["data"]["models"], "inference": predicted["data"]["inference_attempts"]}
        (runtime / "science-verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("Two local baselines trained from ESOL and one routed inference completed.", flush=True)


if __name__ == "__main__":
    main()
