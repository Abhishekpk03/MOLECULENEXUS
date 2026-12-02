"""Curate a public benchmark, train baselines, and qualify models for any protein target and molecule set."""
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
ESOL_URL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv"
ESOL_DOI = "https://doi.org/10.1021/ci034243x"


def fetch_esol_csv() -> tuple[bytes, str]:
    response = httpx.get(ESOL_URL, timeout=20)
    response.raise_for_status()
    source = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("smiles", "property", "value", "unit", "source_identifier", "observed_on", "evidence_kind"))
    for row in source:
        writer.writerow((row["smiles"], "logS", row["measured log solubility in mols per litre"], "log10 mol/L",
                         row["Compound ID"], "", "published_experiment"))
    return output.getvalue().encode("utf-8"), hashlib.sha256(response.content).hexdigest()


def load_molecules(manifest_path: str | None, identifiers: list[str]) -> list[dict]:
    items = []
    if manifest_path:
        path = Path(manifest_path)
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            for ligand in data.get("ligands", []):
                items.append({"name": ligand["name"], "query": ligand["name"], "smiles": ligand.get("smiles")})
        elif path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    if row.get("smiles"):
                        items.append({"name": row.get("name") or row["smiles"][:32], "smiles": row["smiles"]})
    for ident in identifiers:
        items.append({"name": ident, "query": ident, "smiles": None})
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uniprot", default="P00533", help="Primary UniProt accession (e.g. P00533 for EGFR, P04626 for HER2).")
    parser.add_argument("--admet-uniprot", default="Q12809", help="Optional ADMET off-target UniProt (e.g. Q12809 for hERG), or 'none'.")
    parser.add_argument("--molecules", default=str(ROOT / "data" / "egfr-benchmark.json"), help="JSON manifest or CSV of molecules to evaluate.")
    parser.add_argument("--identifier", action="append", default=[], help="Additional PubChem/ChEMBL/name identifier to evaluate.")
    parser.add_argument("--split-method", default="temporal", choices=("temporal", "scaffold", "identity"))
    parser.add_argument("--max-records", type=int, default=400)
    parser.add_argument("--wasm-url", default="http://127.0.0.1:8010")
    parser.add_argument("--out", default="", help="Optional output JSON report path.")
    args = parser.parse_args()

    runtime = ROOT / "runtime" / "transformation-qa"
    root = runtime / f"benchmark-{args.uniprot.lower()}-{uuid4().hex[:8]}"
    root.mkdir(parents=True)
    os.environ.update(
        NEXUS_DATABASE_URL=f"sqlite:///{(root / 'benchmark.db').as_posix()}",
        NEXUS_STORAGE_PATH=str(root / "objects"),
        NEXUS_ENVIRONMENT="development",
        NEXUS_BOOTSTRAP_EMAIL="benchmark@nexus.local",
        NEXUS_BOOTSTRAP_PASSWORD=uuid4().hex,
        NEXUS_SEED_BENCHMARK="false",
        NEXUS_EMBEDDED_WORKER="false",
        NEXUS_ENABLE_PUBLIC_DOWNLOADS="true",
        NEXUS_RDKIT_WASM_URL=args.wasm_url,
    )
    sys.path.insert(0, str(ROOT / "backend"))
    from fastapi.testclient import TestClient
    from app.database import SessionLocal
    from app.jobs import claim_job, run_claimed
    from app.main import app
    from app.models import Job

    logging.getLogger("httpx").setLevel(logging.WARNING)

    with TestClient(app) as client:
        def request(method: str, path: str, **kwargs):
            reply = client.request(method, "/api/v1" + path, **kwargs)
            if not reply.is_success:
                raise RuntimeError(f"{method} {path} -> {reply.status_code}: {reply.text[:400]}")
            return reply.json()

        def run_job(body: dict):
            job = request("POST", "/jobs", json=body)
            with SessionLocal() as db:
                assert claim_job(db, "benchmark-runner") == job["id"]
            run_claimed(job["id"], "benchmark-runner")
            with SessionLocal() as db:
                done = db.get(Job, job["id"])
                if done.status != "completed" or not done.output or done.output["status"] != "completed":
                    raise RuntimeError(f"{done.kind} failed: {done.error or done.output}")
                return done.id, done.output

        request("POST", "/auth/login", json={"email": os.environ["NEXUS_BOOTSTRAP_EMAIL"], "password": os.environ["NEXUS_BOOTSTRAP_PASSWORD"]})
        client.headers["X-Nexus-CSRF"] = client.cookies["nexus_csrf"]
        project_id = request("POST", "/projects", json={"name": f"{args.uniprot} Benchmark"})["id"]

        target_data = request("POST", "/discovery/targets", json={"project_id": project_id, "accession": args.uniprot})
        target = target_data["target"]
        print(f"Target registered: {target['symbol']} ({args.uniprot})", flush=True)

        def curate_and_train(req_body: dict, train_params: dict, target_ctx: str | None = None):
            ds = request("POST", "/datasets/curate-chembl", json=req_body)
            counts = ds["artifact"]["split"]["counts"]
            enough = (ds["artifact"]["split"]["training_ready"] and counts.get("train", 0) >= 10
                      and counts.get("validation", 0) >= 3 and counts.get("calibration", 0) >= 9 and counts.get("test", 0) >= 3)
            if not enough and req_body.get("split_method") == "temporal":
                print(f"Temporal split insufficient ({counts}) for {req_body.get('uniprot_id')}; retrying with identity-disjoint split.", flush=True)
                ds = request("POST", "/datasets/curate-chembl", json={
                    **req_body, "split_method": "identity",
                    "version": f"identity-{ds['version']}"[:64],
                })
            _, trained = run_job({
                "project_id": project_id, "target_id": target_ctx,
                "kind": "train_baselines", "parameters": {**train_params, "dataset_id": ds["id"]},
            })
            return ds, trained

        potency_ds, potency_train = curate_and_train(
            {"project_id": project_id, "target_id": target["id"], "uniprot_id": args.uniprot,
             "standard_types": ["IC50"], "unit": "dimensionless", "split_method": args.split_method, "max_records": args.max_records},
            {"service": "activity", "property": "pIC50", "unit": "dimensionless"},
            target["id"],
        )
        print(f"Potency curated ({potency_ds['record_count']} rows, {potency_ds['artifact']['split']['method']}) and qualified.", flush=True)

        admet_train = None
        if args.admet_uniprot.lower() != "none":
            admet_prop = "herg" if args.admet_uniprot.upper() == "Q12809" else "offtarget_pIC50"
            admet_ds, admet_train = curate_and_train(
                {"project_id": project_id, "uniprot_id": args.admet_uniprot, "standard_types": ["IC50"],
                 "property_override": admet_prop, "unit": "dimensionless",
                 "split_method": args.split_method, "max_records": args.max_records},
                {"service": "toxicity", "property": admet_prop, "unit": "dimensionless"},
            )
            print(f"ADMET/off-target curated ({admet_ds['record_count']} rows, {admet_ds['artifact']['split']['method']}) and qualified.", flush=True)

        esol_bytes, esol_hash = fetch_esol_csv()
        sol_ds = request("POST", "/datasets/import",
                         data={"project_id": project_id, "name": "Delaney ESOL", "version": esol_hash[:16],
                               "source_url": ESOL_DOI, "license": "Public dataset reference.", "split_method": "identity"},
                         files={"file": ("esol.csv", esol_bytes, "text/csv")})
        _, sol_train = run_job({"project_id": project_id, "kind": "train_baselines", "parameters": {
            "dataset_id": sol_ds["id"], "service": "solubility", "property": "logS", "unit": "log10 mol/L"}})

        evaluated = []
        for entry in load_molecules(args.molecules if Path(args.molecules).exists() else None, args.identifier):
            try:
                if entry.get("smiles"):
                    mol = request("POST", "/molecules", json={"project_id": project_id, "name": entry["name"], "smiles": entry["smiles"]})
                else:
                    hits = request("GET", "/discovery/compounds", params={"query": entry["query"], "kind": "auto"}).get("items", [])
                    if not hits:
                        continue
                    hit = hits[0]
                    mol = request("POST", "/discovery/compounds", json={"project_id": project_id, "source": hit["source"], "identifier": hit["identifier"]})["molecule"]
                _, act = run_job({"project_id": project_id, "target_id": target["id"], "molecule_id": mol["id"], "kind": "activity"})
                _, sol = run_job({"project_id": project_id, "molecule_id": mol["id"], "kind": "solubility"})
                tox_pred = None
                if admet_train:
                    _, tox = run_job({"project_id": project_id, "molecule_id": mol["id"], "kind": "toxicity"})
                    tox_pred = tox["predictions"][0] if tox.get("predictions") else None
                evaluated.append({"name": mol["name"], "inchikey": mol.get("inchikey"),
                                  "activity": act["predictions"][0], "solubility": sol["predictions"][0], "toxicity": tox_pred})
            except RuntimeError as error:
                print(f"Skipped {entry['name']}: {error}", flush=True)

        report = {
            "target": {"symbol": target["symbol"], "uniprot_id": args.uniprot},
            "potency_models": potency_train["data"]["models"],
            "admet_models": admet_train["data"]["models"] if admet_train else [],
            "solubility_models": sol_train["data"]["models"],
            "evaluated_molecules": evaluated,
        }
        out_path = Path(args.out) if args.out else runtime / f"benchmark-{args.uniprot.lower()}.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Benchmark report written to {out_path} ({len(evaluated)} molecules evaluated).", flush=True)


if __name__ == "__main__":
    main()
