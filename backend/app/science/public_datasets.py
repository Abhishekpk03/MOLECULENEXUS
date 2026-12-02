"""Public MoleculeNet benchmark dataset loaders with strict provenance and validation."""
import csv
import gzip
import hashlib
import io
import math
import httpx
from fastapi import HTTPException
from ..config import get_settings

PUBLIC_PRESETS = {
    "esol": {
        "id": "esol",
        "name": "Delaney ESOL Solubility",
        "service": "solubility",
        "task_type": "regression",
        "property": "logS",
        "unit": "log10 mol/L",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv",
        "source_url": "https://doi.org/10.1021/ci034243x",
        "license": "Published ESOL benchmark (Delaney 2004). Retain upstream citation.",
        "smiles_col": "smiles",
        "value_col": "measured log solubility in mols per litre",
        "id_col": "Compound ID",
        "binary": False,
        "max_rows": 2000,
    },
    "bbbp": {
        "id": "bbbp",
        "name": "MoleculeNet BBBP (Blood-Brain Barrier)",
        "service": "permeability",
        "task_type": "classification",
        "property": "bbbp",
        "unit": "probability",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/BBBP.csv",
        "source_url": "https://doi.org/10.1021/ci300124c",
        "license": "Published BBBP benchmark (Martins et al. 2012). Retain upstream citation.",
        "smiles_col": "smiles",
        "value_col": "p_np",
        "id_col": "name",
        "binary": True,
        "max_rows": 2500,
    },
    "bace": {
        "id": "bace",
        "name": "MoleculeNet BACE-1 Inhibition",
        "service": "activity",
        "task_type": "classification",
        "property": "bace",
        "unit": "probability",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/bace.csv",
        "source_url": "https://doi.org/10.1021/acs.jcim.6b00290",
        "license": "Published BACE benchmark (Subramanian et al. 2016). Retain upstream citation.",
        "smiles_col": "mol",
        "value_col": "Class",
        "id_col": "CID",
        "binary": True,
        "max_rows": 2000,
    },
    "clintox": {
        "id": "clintox",
        "name": "MoleculeNet ClinTox (Clinical Toxicity)",
        "service": "toxicity",
        "task_type": "classification",
        "property": "clintox",
        "unit": "probability",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/clintox.csv.gz",
        "source_url": "https://doi.org/10.1016/j.chembiol.2016.07.023",
        "license": "Published ClinTox benchmark (Gayvert et al. 2016). Retain upstream citation.",
        "smiles_col": "smiles",
        "value_col": "CT_TOX",
        "id_col": "smiles",
        "binary": True,
        "max_rows": 2000,
    },
    "tox21": {
        "id": "tox21",
        "name": "MoleculeNet Tox21 (NR-AR)",
        "service": "toxicity",
        "task_type": "classification",
        "property": "tox21_nr_ar",
        "unit": "probability",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz",
        "source_url": "https://tripod.nih.gov/tox21/challenge/",
        "license": "Public NIH/NCATS Tox21 Challenge benchmark. Retain upstream attribution.",
        "smiles_col": "smiles",
        "value_col": "NR-AR",
        "id_col": "mol_id",
        "binary": True,
        "max_rows": 3500,
    },
    "hiv": {
        "id": "hiv",
        "name": "MoleculeNet HIV Antiviral Activity",
        "service": "activity",
        "task_type": "classification",
        "property": "hiv_active",
        "unit": "probability",
        "url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/HIV.csv",
        "source_url": "https://wiki.nci.nih.gov/display/NCIDTPdata/AIDS+Antiviral+Screen+Data",
        "license": "Public NCI/DTP AIDS Antiviral Screen (MoleculeNet). Retain upstream attribution.",
        "smiles_col": "smiles",
        "value_col": "HIV_active",
        "id_col": "smiles",
        "binary": True,
        "max_rows": 4500,
    },
}


def list_public_presets() -> list[dict]:
    return [
        {k: v for k, v in item.items() if k not in {"smiles_col", "value_col", "id_col", "binary", "max_rows"}}
        for item in PUBLIC_PRESETS.values()
    ]


def fetch_public_preset(preset_id: str, *, client: httpx.Client | None = None, max_rows: int | None = None) -> tuple[bytes, str, dict]:
    if preset_id not in PUBLIC_PRESETS:
        raise HTTPException(404, f"Unknown public benchmark preset: {preset_id}")
    if not get_settings().enable_public_downloads and client is None:
        raise HTTPException(503, "Public retrieval is disabled. Enable NEXUS_ENABLE_PUBLIC_DOWNLOADS to import public benchmarks.")
    spec = PUBLIC_PRESETS[preset_id]
    own_client = client is None
    session = client or httpx.Client(timeout=30, follow_redirects=True)
    try:
        reply = session.get(spec["url"])
        reply.raise_for_status()
        raw_bytes = reply.content
    except httpx.HTTPError as error:
        raise HTTPException(503, f"Could not retrieve {spec['name']} from upstream source.") from error
    finally:
        if own_client:
            session.close()

    digest = hashlib.sha256(raw_bytes).hexdigest()
    text_bytes = gzip.decompress(raw_bytes) if spec["url"].endswith(".gz") else raw_bytes
    reader = csv.DictReader(io.StringIO(text_bytes.decode("utf-8-sig", errors="replace")))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("smiles", "property", "value", "unit", "source_identifier", "observed_on", "evidence_kind"))

    cap = min(max_rows or spec["max_rows"], 4900)
    kept = 0
    for idx, row in enumerate(reader, start=1):
        if kept >= cap:
            break
        smiles = (row.get(spec["smiles_col"]) or "").strip()
        raw_val = (row.get(spec["value_col"]) or "").strip()
        if not smiles or not raw_val:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        if not math.isfinite(val):
            continue
        if spec["binary"] and val not in (0.0, 1.0):
            continue
        ident = (row.get(spec["id_col"]) or f"{preset_id}-{idx}").strip()[:450]
        writer.writerow((smiles, spec["property"], str(int(val) if spec["binary"] else val),
                         spec["unit"], f"{preset_id}:{idx}:{ident}", "", "published_experiment"))
        kept += 1
    if kept == 0:
        raise HTTPException(422, f"No valid observations were parsed from {spec['name']}.")
    return output.getvalue().encode("utf-8"), digest, {**spec, "record_count": kept}
