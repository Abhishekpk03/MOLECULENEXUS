"""Import and curate source-linked ChEMBL biochemical activity for any protein target and molecule."""
import csv
import hashlib
import io
import math
from datetime import datetime, timezone
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from ..config import get_settings
from ..models import Assay, Molecule, MoleculeVersion, Target
from ..repository import current_molecule_version, provenance


BASE_URL = "https://www.ebi.ac.uk/chembl/api/data"
CHEMBL_LICENSE = "ChEMBL database CC BY-SA 3.0. Preserve attribution and upstream terms."
PROPERTY_MAP = {"IC50": "pIC50", "Ki": "pKi", "Kd": "pKd"}


def resolve_target_chembl_id(client: httpx.Client, *, uniprot_id: str | None = None,
                             target_chembl_id: str | None = None) -> tuple[str, str]:
    """Resolve a UniProt accession or ChEMBL target ID to (target_chembl_id, pref_name)."""
    if target_chembl_id:
        reply = client.get(f"{BASE_URL}/target/{target_chembl_id}.json")
        if reply.status_code == 404:
            raise HTTPException(404, f"ChEMBL target {target_chembl_id} was not found.")
        reply.raise_for_status()
        data = reply.json()
        return data["target_chembl_id"], data.get("pref_name") or data["target_chembl_id"]
    if not uniprot_id:
        raise HTTPException(422, "Provide either a UniProt accession or a ChEMBL target identifier.")
    targets = client.get(f"{BASE_URL}/target.json", params={
        "target_components__accession": uniprot_id, "target_type": "SINGLE PROTEIN", "limit": 10})
    targets.raise_for_status()
    matches = [record for record in targets.json().get("targets", [])
               if any(component.get("accession") == uniprot_id for component in record.get("target_components", []))]
    if not matches:
        raise HTTPException(404, f"No single-protein ChEMBL target matched UniProt accession {uniprot_id}.")
    if len(matches) > 1:
        # Prefer human or exact single-component match when multiple entries exist.
        exact = [m for m in matches if len(m.get("target_components", [])) == 1]
        if len(exact) == 1:
            matches = exact
        else:
            raise HTTPException(409, f"Multiple ChEMBL targets matched {uniprot_id}; specify target_chembl_id explicitly.")
    return matches[0]["target_chembl_id"], matches[0].get("pref_name") or matches[0]["target_chembl_id"]


def curate_target_activities(*, uniprot_id: str | None = None, target_chembl_id: str | None = None,
                             standard_types: tuple[str, ...] = ("IC50", "Ki", "Kd"),
                             property_override: str | None = None, unit: str = "dimensionless",
                             max_records: int = 1000, client: httpx.Client | None = None) -> tuple[bytes, str, dict]:
    """Fetch and standardize ChEMBL biochemical binding records for any protein target into observation CSV."""
    if not get_settings().enable_public_downloads and client is None:
        raise HTTPException(503, "Public retrieval is disabled. Enable NEXUS_ENABLE_PUBLIC_DOWNLOADS to curate from ChEMBL.")
    types = tuple(t for t in standard_types if t in PROPERTY_MAP)
    if not types:
        raise HTTPException(422, "Supported ChEMBL standard types are IC50, Ki, and Kd.")
    max_records = max(1, min(max_records, 5000))
    own_client = client is None
    session = client or httpx.Client(timeout=25, follow_redirects=True)
    try:
        chembl_target, target_name = resolve_target_chembl_id(session, uniprot_id=uniprot_id, target_chembl_id=target_chembl_id)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("smiles", "property", "value", "unit", "source_identifier", "observed_on", "evidence_kind"))
        hasher = hashlib.sha256()
        seen_ids: set[str] = set()
        kept = 0
        offset = 0
        page_size = min(250, max_records)
        while kept < max_records:
            reply = session.get(f"{BASE_URL}/activity.json", params={
                "target_chembl_id": chembl_target,
                "standard_type__in": ",".join(types),
                "assay_type": "B",
                "pchembl_value__isnull": "false",
                "limit": page_size,
                "offset": offset,
            })
            reply.raise_for_status()
            hasher.update(reply.content)
            payload = reply.json()
            activities = payload.get("activities") or []
            if not activities:
                break
            for activity in activities:
                if kept >= max_records:
                    break
                smiles = (activity.get("canonical_smiles") or "").strip()
                prop = property_override or PROPERTY_MAP.get(activity.get("standard_type"))
                if not smiles or not prop or activity.get("standard_relation") != "=" or activity.get("pchembl_value") is None:
                    continue
                try:
                    value = float(activity["pchembl_value"])
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(value):
                    continue
                act_id = str(activity.get("activity_id") or "")
                if not act_id or act_id in seen_ids:
                    continue
                seen_ids.add(act_id)
                doc_id = activity.get("document_chembl_id") or "unknown"
                year = activity.get("document_year")
                observed_on = f"{int(year):04d}-01-01" if isinstance(year, int) and 1900 <= year <= 2100 else ""
                writer.writerow((smiles, prop, f"{value:.4f}", unit, f"chembl:{act_id}:{doc_id}", observed_on, "published_experiment"))
                kept += 1
            if not (payload.get("page_meta") or {}).get("next"):
                break
            offset += len(activities)
        if kept == 0:
            raise HTTPException(404, f"No curated pChEMBL binding observations were found for {chembl_target}.")
        digest = hasher.hexdigest()
        meta = {
            "target_chembl_id": chembl_target,
            "target_name": target_name,
            "uniprot_id": uniprot_id,
            "standard_types": list(types),
            "record_count": kept,
            "source_url": f"https://www.ebi.ac.uk/chembl/target_report_card/{chembl_target}/",
            "license": CHEMBL_LICENSE,
            "source_sha256": digest,
        }
        return output.getvalue().encode("utf-8"), digest, meta
    finally:
        if own_client:
            session.close()


def import_activity(db, user, molecule: Molecule, target: Target) -> dict:
    if not get_settings().enable_public_downloads or not molecule.inchikey or not target.uniprot_id:
        return {"status": "unavailable", "message": "Verified molecular identity, target accession and public-source access are required for assay import."}
    with httpx.Client(timeout=25, follow_redirects=True) as client:
        compounds = client.get(f"{BASE_URL}/molecule.json", params={"molecule_structures__standard_inchi_key": molecule.inchikey, "limit": 10})
        compounds.raise_for_status()
        matches = [record for record in compounds.json().get("molecules", []) if (record.get("molecule_structures") or {}).get("standard_inchi_key") == molecule.inchikey]
        targets = client.get(f"{BASE_URL}/target.json", params={"target_components__accession": target.uniprot_id, "target_type": "SINGLE PROTEIN", "limit": 10})
        targets.raise_for_status()
        target_matches = [record for record in targets.json().get("targets", []) if any(component.get("accession") == target.uniprot_id for component in record.get("target_components", []))]
        if len(matches) != 1 or len(target_matches) != 1:
            return {"status": "unavailable", "message": "ChEMBL identity or target lookup is ambiguous. A source curator must resolve the accession."}
        response = client.get(f"{BASE_URL}/activity.json", params={"molecule_chembl_id": matches[0]["molecule_chembl_id"], "target_chembl_id": target_matches[0]["target_chembl_id"],
                              "standard_type__in": "IC50,Ki,Kd", "assay_type": "B", "pchembl_value__isnull": "false", "limit": 100})
        response.raise_for_status()
        checksum = hashlib.sha256(response.content).hexdigest()
        dataset_version = "chembl-response-sha256-" + checksum[:16]
        molecular_version = current_molecule_version(db, molecule)
        imported = []
        for activity in response.json().get("activities", []):
            property_name = {"IC50": "pIC50", "Ki": "pKi", "Kd": "pKd"}.get(activity.get("standard_type"))
            if not property_name or activity.get("standard_relation") != "=" or activity.get("pchembl_value") is None:
                continue
            value = float(activity["pchembl_value"])
            if not math.isfinite(value):
                continue
            source_id = str(activity["activity_id"])
            if db.scalar(select(Assay).where(Assay.organisation_id == user.organisation_id, Assay.molecule_version_id == molecular_version.id, Assay.source_id == source_id)):
                continue
            source = f"https://www.ebi.ac.uk/chembl/explore/activities/{source_id}"
            conditions = {"assay_chembl_id": activity.get("assay_chembl_id"), "standard_type": activity.get("standard_type"),
                          "standard_value": activity.get("standard_value"), "standard_units": activity.get("standard_units"),
                          "document_chembl_id": activity.get("document_chembl_id"), "target_chembl_id": activity.get("target_chembl_id")}
            prov = provenance(db, user, molecule.project_id, source, source_id, "source_verified", molecule_version=str(molecular_version.version), target_version=target.version,
                              dataset_version=dataset_version, source_timestamp=datetime.now(timezone.utc).isoformat(), content_hash=checksum,
                              license="ChEMBL database CC BY-SA 3.0. Preserve attribution and upstream terms.", details={"source_record": activity, "quantity": "ChEMBL-reported pChEMBL value", "conditions": conditions})
            assay = Assay(organisation_id=user.organisation_id, project_id=molecule.project_id, molecule_id=molecule.id, molecule_version_id=molecular_version.id,
                          target_id=target.id, assay_type=f"Biochemical binding · {activity['standard_type']}", property=property_name, value=value, unit="dimensionless",
                          source_id=source_id, conditions=conditions, provenance_id=prov.id, validation_status="source_verified")
            db.add(assay); db.flush(); imported.append(assay.id)
    return {"status": "completed", "source": "ChEMBL", "imported_assay_ids": imported, "dataset_version": dataset_version,
            "message": "Source-reported biochemical observations imported. Cross-assay and mutant interpretations require review."}
