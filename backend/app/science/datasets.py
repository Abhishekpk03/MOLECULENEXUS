import csv
import hashlib
import io
import math
from collections import Counter
from datetime import date

from fastapi import HTTPException

from .chemistry import RDKIT_AVAILABLE, feature_version, profile_smiles


COLUMNS = ("smiles", "property", "value", "unit", "source_identifier", "observed_on", "evidence_kind")
CORE_COLUMNS = set(COLUMNS) - {"observed_on"}
OBSERVED_EVIDENCE = {"published_experiment", "verified_experiment", "laboratory_observation", "qc_accepted_laboratory"}


def split_records(records: list[dict], method: str) -> dict:
    counts = {"train": 0, "validation": 0, "calibration": 0, "test": 0, "excluded": 0}
    if method == "scaffold" and not RDKIT_AVAILABLE:
        raise HTTPException(503, "A usable RDKit installation is required for scaffold splitting. Use the temporal split when observation dates are available.")
    groups: dict[str, list[dict]] = {}
    for record in records:
        if record["evidence_kind"] not in OBSERVED_EVIDENCE or method == "temporal" and not record["observed_on"]:
            record["split"] = "excluded"
            counts["excluded"] += 1
            continue
        key = record["scaffold_group"] if method == "scaffold" else record["identity"]
        groups.setdefault(key, []).append(record)
    if method == "temporal":
        # Put each identity at its latest observation date and hold out whole date groups.
        dates: dict[str, list[dict]] = {}
        for group in groups.values():
            dates.setdefault(max(row["observed_on"] for row in group), []).extend(group)
        days = sorted(dates)
        ordered = [dates[day] for day in days]
    else:
        ordered = [groups[key] for key in sorted(groups, key=lambda key: hashlib.sha256(key.encode()).digest())]
    if len(ordered) < 4:
        for group in ordered:
            for record in group:
                record["split"] = "excluded"
                counts["excluded"] += 1
        return {"method": method, "groups": len(ordered), "counts": counts, "training_ready": False}
    train_end = max(1, min(len(ordered) - 3, int(len(ordered) * .60)))
    validation_end = max(train_end + 1, min(len(ordered) - 2, int(len(ordered) * .73)))
    calibration_end = max(validation_end + 1, min(len(ordered) - 1, int(len(ordered) * .88)))
    for index, group in enumerate(ordered):
        partition, start = ("train", 0) if index < train_end else ("validation", train_end) if index < validation_end else (
            ("calibration", validation_end) if index < calibration_end else ("test", calibration_end))
        for record in group:
            # Remove older repeats that would put an earlier date into a later holdout.
            assigned = "excluded" if method == "temporal" and record["observed_on"] < days[start] else partition
            record["split"] = assigned
            counts[assigned] += 1
    return {"method": method, "groups": len(ordered), "counts": counts,
            "training_ready": bool(feature_version()) and all(counts[key] for key in ("train", "validation", "calibration", "test"))}


def parse_dataset(content: bytes, method: str, *, trusted_qc: bool = False) -> tuple[list[dict], dict, dict]:
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
        if not reader.fieldnames or not CORE_COLUMNS.issubset(reader.fieldnames) or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise HTTPException(422, "CSV requires unique headers for smiles, property, value, unit, source_identifier and evidence_kind. Temporal splits also need observed_on.")
        records = []
        identities = set()
        missing: Counter = Counter()
        duplicates = 0
        for row_number, raw in enumerate(reader, start=2):
            if row_number > 5001:
                raise HTTPException(422, "A dataset release supports up to 5,000 observations.")
            row = {field: (raw.get(field) or "").strip() for field in COLUMNS}
            absent = [field for field in COLUMNS if not row[field]]
            missing.update(absent)
            if CORE_COLUMNS.intersection(absent):
                continue
            if None in raw or len(row["property"]) > 100 or len(row["unit"]) > 64 or len(row["source_identifier"]) > 500:
                raise HTTPException(422, f"Row {row_number} has invalid columns or field lengths.")
            if row["evidence_kind"] not in OBSERVED_EVIDENCE | {"simulation", "development_fixture", "model_prediction"}:
                raise HTTPException(422, f"Row {row_number} has an unsupported evidence_kind.")
            if row["evidence_kind"] == "qc_accepted_laboratory" and not trusted_qc:
                raise HTTPException(422, "Use the dataset release workflow to bring QC-accepted project observations into a dataset.")
            try:
                value = float(row["value"])
                if not math.isfinite(value):
                    raise ValueError("non-finite value")
                observed = date.fromisoformat(row["observed_on"]).isoformat() if row["observed_on"] else None
                profile = profile_smiles(row["smiles"])
            except (ValueError, HTTPException) as error:
                raise HTTPException(422, f"Row {row_number} requires valid SMILES, finite value and an ISO observation date when supplied.") from error
            identity = profile.get("inchikey") or profile["smiles"]
            key = (identity, row["property"], row["unit"], value, row["source_identifier"], row["evidence_kind"], observed)
            if key in identities:
                duplicates += 1
                continue
            identities.add(key)
            records.append({**row, "smiles": profile["smiles"], "value": value, "identity": identity,
                            "scaffold_group": profile.get("scaffold") or "acyclic",
                            "observed_on": observed, "source_row": row_number})
        if not records:
            raise HTTPException(422, "This file contains no complete observations.")
    except (UnicodeDecodeError, csv.Error) as error:
        raise HTTPException(422, f"Upload a valid UTF-8 CSV. {error}") from error
    split = split_records(records, method)
    quality = {
        "read_rows": row_number - 1,
        "retained_rows": len(records),
        "incomplete_rows": row_number - 1 - len(records) - duplicates,
        "duplicate_rows": duplicates,
        "missing": dict(missing),
        "evidence_counts": dict(Counter(row["evidence_kind"] for row in records)),
        "endpoints": [{"property": prop, "unit": unit, "count": count} for (prop, unit), count in
                      sorted(Counter((row["property"], row["unit"]) for row in records).items())],
        "structural_validation": f"RDKit {feature_version()}" if feature_version() else "SMILES format checks only. Chemical validation pending.",
    }
    return records, quality, split
