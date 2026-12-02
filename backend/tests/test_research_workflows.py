from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from app.api import discovery
from app.database import SessionLocal
from app.jobs import claim_job, run_claimed
from app.models import DatasetArtifact, Job, ModelVersion, ScientificModel, User
from app.science.acquisition import expected_improvement
from app.science.baselines import FEATURES, fit
from app.science.chemistry import RDKIT_AVAILABLE
from app.science.contracts import ScientificPrediction, ServiceOutput
from app.science.structures import atom_site_fields
from app.science.virtual import TransformParameters, transform


def submit(client, path, values):
    response = client.post("/api/v1" + path, json=values)
    assert response.is_success, response.text
    return response.json()


def register_ethanol(client, project_id):
    return submit(client, "/molecules", {"project_id": project_id, "name": "Ethanol", "smiles": "CCO"})


def finish(job_id):
    worker = "research-test-worker"
    with SessionLocal() as db:
        assert claim_job(db, worker) == job_id
    run_claimed(job_id, worker)
    with SessionLocal() as db:
        result = db.get(Job, job_id)
        assert result.status == "completed"
        return result.output


def test_workspace_pins_version_conflicts_and_restores_history(client, project_id, target):
    molecule = register_ethanol(client, project_id)
    path = f"/api/v1/workspace/{project_id}"
    response = client.patch(path, json={"revision": 0, "target_id": target["id"], "molecule_id": molecule["id"], "stage": "evaluate"})
    assert response.status_code == 200
    assert response.json()["selection"]["molecule_version"] == 1
    submit(client, f"/molecules/{molecule['id']}/versions", {"smiles": "CCCO", "reason": "Create a separate structure version"})
    assert client.get(path).json()["selection"]["molecule_version"] == 1
    assert client.patch(path, json={"revision": 0, "molecule_id": None}).status_code == 409
    assert client.patch(path, json={"revision": 1, "molecule_version": 2}).json()["revision"] == 2
    assert len(client.get(path).json()["history"]) == 2
    assert client.patch(path, json={"revision": 2, "molecule_version": 1}).json()["selection"]["molecule_version"] == 1


def test_public_resolution_imports_source_identity_and_sequence(client, project_id, monkeypatch):
    # Recorded shapes of upstream responses are represented by explicit transport fixtures.
    def transport(request):
        if request.url.host == "pubchem.ncbi.nlm.nih.gov":
            return httpx.Response(200, json={"PropertyTable": {"Properties": [{
                "CID": 702, "Title": "Ethanol", "SMILES": "CCO", "InChIKey": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "MolecularFormula": "C2H6O",
            }]}})
        if request.url.host == "rest.uniprot.org" and request.url.path.endswith("/P00533.json"):
            return httpx.Response(200, json={"primaryAccession": "P00533", "uniProtkbId": "EGFR_HUMAN", "genes": [{"geneName": {"value": "EGFR"}}],
                                             "sequence": {"length": 5, "value": "ACDEF"}, "uniProtKBCrossReferences": [{"database": "PDB", "id": "1M17"}]})
        return httpx.Response(404)

    monkeypatch.setattr(discovery, "gateway", lambda: httpx.Client(transport=httpx.MockTransport(transport)))
    record = client.get("/api/v1/discovery/compounds", params={"query": "ethanol"}).json()["items"][0]
    assert record["source"] == "PubChem" and record["identifier"] == "702"
    create = {"project_id": project_id, "identifier": "702", "source": "PubChem"}
    first = submit(client, "/discovery/compounds", create)
    repeated = submit(client, "/discovery/compounds", create)
    assert repeated["reused"] and first["molecule"]["id"] == repeated["molecule"]["id"]
    hit = client.get("/api/v1/discovery/targets", params={"query": "P00533"}).json()["items"][0]
    assert hit["pdb_ids"] == ["1M17"]
    imported = submit(client, "/discovery/targets", {"project_id": project_id, "accession": "P00533"})
    assert imported["sequence"]["length"] == 5
    target_id = imported["target"]["id"]
    assert client.get(f"/api/v1/targets/{target_id}").json()["sequences"][0]["id"] == imported["sequence"]["id"]
    assert client.post(f"/api/v1/targets/{target_id}/sequences", json={"fasta": ">x\nACD\n>y\nA", "source": "test fixture"}).status_code == 422


def test_dataset_partition_and_qc_release(client, project_id):
    header = "smiles,property,value,unit,source_identifier,observed_on,evidence_kind"
    rows = [f"{smiles},logS,-1,mol/L,fixture-{index},2026-01-{index:02d},published_experiment"
            for index, smiles in enumerate(("CCO", "CC", "CCC", "CCCC", "CCCO", "CO"), start=1)]
    rows += [rows[0], "CCO,logS,-3,mol/L,simulation,2026-02-01,simulation"]
    imported = client.post("/api/v1/datasets/import",
                           data={"project_id": project_id, "name": "Transport fixtures", "version": "1", "source_url": "test-only-reference", "license": "test-only"},
                           files={"file": ("test.csv", "\n".join([header, *rows]), "text/csv")})
    assert imported.status_code == 201, imported.text
    dataset = imported.json()
    artifact = dataset["artifact"]
    assert artifact["quality"]["duplicate_rows"] == 1
    assert artifact["split"]["counts"]["excluded"] == 1
    assert all(artifact["split"]["counts"][key] > 0 for key in ("train", "validation", "calibration", "test"))
    standardized = client.get(f"/api/v1/files/{artifact['records_key']}").json()
    assert len(standardized) == 7
    assert all(row["split"] == "excluded" for row in standardized if row["evidence_kind"] == "simulation")
    with SessionLocal() as db:
        assert db.scalar(select(DatasetArtifact).where(DatasetArtifact.dataset_id == dataset["id"])).records_key == artifact["records_key"]
    molecule = register_ethanol(client, project_id)
    experiment = submit(client, "/experiments", {"project_id": project_id, "molecule_id": molecule["id"], "name": "Observation eligibility fixture",
        "property": "logS", "unit": "mol/L", "scientific_reason": "Test isolation of accepted QC results", "protocol": "Software-only fixture protocol"})
    path = f"/experiments/{experiment['id']}"
    submit(client, path + "/approval", {"decision": "approved", "confirmed": True, "reason": "Test fixture approval"})
    result = submit(client, path + "/results", {"value": -2, "unit": "mol/L", "source_identifier": "software-only", "evidence_kind": "experimental"})
    release_path = f"/datasets/{dataset['id']}/releases"
    payload = {"version": "2", "license": "test-only", "observations": [{"result_id": result["id"], "observed_on": "2026-03-01"}]}
    assert client.post("/api/v1" + release_path, json=payload).status_code == 422
    submit(client, f"/results/{result['id']}/qc", {"quality_status": "accepted", "reason": "Accept fixture for eligibility test"})
    derived = submit(client, release_path, payload)
    assert derived["artifact"]["processing"]["qc_observation_ids"] == [result["id"]]
    assert derived["id"] != dataset["id"]


def test_response_simulation_runs_worker_and_stays_out_of_predictions(client, project_id):
    molecule = register_ethanol(client, project_id)
    job = submit(client, "/jobs", {"project_id": project_id, "molecule_id": molecule["id"], "kind": "response_simulation",
        "parameters": {"dose_mg": 10, "volume_l": 2, "clearance_l_h": 1, "ec50_mg_l": 5, "max_effect_pct": 100, "duration_h": 8}})
    result = finish(job["id"])
    assert result["data"]["evidence_kind"] == "simulation"
    assert result["data"]["points"][0]["concentration_mg_l"] == 5
    assert result["data"]["points"][0]["effect_pct"] == 50
    assert result["data"]["points"][-1]["concentration_mg_l"] < 5
    assert client.get("/api/v1/predictions", params={"project_id": project_id}).json()["items"] == []


def test_pocket_uses_uploaded_coordinate_geometry_and_pins_protein(client, project_id, target):
    def atom(serial, group, symbol, residue, chain, index, x):
        return f"{group:<6}{serial:5d} {symbol:^4} {residue:>3} {chain}{index:4d}    {x:8.3f}{0:8.3f}{0:8.3f}{1:6.2f}{20:6.2f}           C"

    pdb = "\n".join([atom(1, "ATOM", "CA", "ALA", "A", 10, 0), atom(2, "ATOM", "CA", "GLY", "A", 11, 30),
                     atom(3, "HETATM", "C1", "LIG", "A", 90, 2), atom(4, "HETATM", "C2", "LIG", "A", 90, 3),
                     atom(5, "HETATM", "C3", "LIG", "A", 90, 4), "END"])
    uploaded = client.post(f"/api/v1/targets/{target['id']}/structures", files={"file": ("geometry.pdb", pdb, "chemical/x-pdb")})
    assert uploaded.status_code == 201, uploaded.text
    protein = uploaded.json()
    pocket = submit(client, f"/proteins/{protein['id']}/pockets", {"chain": "A", "residue_number": 90, "ligand_name": "LIG"})
    assert pocket["center"] == [3, 0, 0]
    assert pocket["residues"][0]["minimum_distance_angstrom"] == 2
    assert len(pocket["residues"]) == 1
    molecule = register_ethanol(client, project_id)
    request = {"project_id": project_id, "molecule_id": molecule["id"], "molecule_version": 1, "target_id": target["id"],
               "pocket_id": pocket["id"], "services": ["docking"], "idempotency_key": "pocket-test"}
    result = submit(client, "/evaluations", request)["jobs"][0]
    assert result["input"]["binding_site"]["protein_id"] == protein["id"]
    assert submit(client, "/evaluations", request)["jobs"][0]["id"] == result["id"]


def test_assistant_waits_for_confirmation_and_uses_snapshot(client, project_id):
    molecule = register_ethanol(client, project_id)
    assert client.patch(f"/api/v1/workspace/{project_id}", json={"revision": 0, "molecule_id": molecule["id"]}).is_success
    result = submit(client, "/assistant/turns", {"project_id": project_id, "message": "Run solubility analysis"})
    assert result["turn"]["provider"] == "local rules"
    assert result["turn"]["proposal"]["services"] == ["solubility"]
    assert not client.get("/api/v1/jobs").json()["items"]
    path = f"/assistant/threads/{result['thread']['id']}/turns/{result['turn']['id']}/execute"
    assert client.post("/api/v1" + path, json={"confirmed": False}).status_code == 422
    first = submit(client, path, {"confirmed": True})
    assert submit(client, path, {"confirmed": True}) == first
    assert finish(first["job_ids"][0])["status"] == "unavailable"


def test_router_falls_back_and_pins_executed_model(client, project_id, monkeypatch):
    molecule = register_ethanol(client, project_id)
    with SessionLocal() as db:
        user = db.scalar(select(User))
        for name, error in (("First fit", 0.5), ("Alternate fit", 0.8)):
            model = ScientificModel(organisation_id=user.organisation_id, project_id=project_id, name=name, family="Test adapter",
                                    service="solubility", supported_properties=["logS"], status="CONNECTED")
            db.add(model)
            db.flush()
            db.add(ModelVersion(organisation_id=user.organisation_id, project_id=project_id, model_id=model.id, version=name,
                                deployment_status="connected", validation_status="scientifically_validated",
                                validation={"scaffold_split": {}, "comparison_key": "matched", "unit": "log10 mol/L", "metrics": {"validation": {"rmse": error}}},
                                applicability={"required_features": []}, calibration={"status": "validated"}))
        db.commit()

    def adapter(kind, inputs, model, credential=None):
        if model["version"] == "First fit":
            return ServiceOutput(service=kind, status="failed", message="Deliberate fixture failure")
        return ServiceOutput(service=kind, status="completed", message="Fixture response", predictions=[ScientificPrediction(
            property="logS", value=-1, unit="log10 mol/L", model_name="Alternate fit", model_version=model["version"],
            dataset_source="explicit QA fixture", dataset_version="test", ood_status="in_domain", calibration_status="validated",
            timestamp=datetime.now(timezone.utc).isoformat(), recommended_action="test only", explanation="test only", status="completed", validation_status="computational_prediction")])

    monkeypatch.setattr("app.jobs.call_service", adapter)
    job = submit(client, "/jobs", {"project_id": project_id, "molecule_id": molecule["id"], "kind": "solubility"})
    outputs = finish(job["id"])
    assert [attempt["status"] for attempt in outputs["data"]["inference_attempts"]] == ["failed", "completed"]
    assert client.get("/api/v1/predictions").json()["items"][0]["model_version"] == "Alternate fit"


def test_baselines_fit_numeric_holdouts_and_expected_improvement():
    def rows(start, count):
        return [{"x": [float(index)] * len(FEATURES), "fp": f"{index + 1:x}", "y": 3 * index + 1.0}
                for index in range(start, start + count)]
    partitions = {"train": rows(0, 20), "validation": rows(20, 5), "calibration": rows(25, 10), "test": rows(35, 5)}
    ridge, ridge_metrics = fit("ridge", partitions)
    neighbor, neighbor_metrics = fit("morgan_knn", partitions)
    assert ridge["method"] != neighbor["method"]
    assert ridge_metrics["test"]["rmse"] < neighbor_metrics["test"]["rmse"]
    assert ridge["half_width"] > 0
    assert expected_improvement(4, 0, 3, "maximize") == 1
    assert expected_improvement(4, 0, 3, "minimize") == 0


def test_mm_cif_atom_loop_parser_handles_quoted_fields_and_rejects_partial_rows():
    source = """data_fixture
_audit.creation_method
;Software-only fixture
with multiline text
;
loop_
_atom_site.id
_atom_site.label_atom_id
_atom_site.Cartn_x
1 'A1' 0.0
2 "A 2" 1.25
#
"""
    fields = atom_site_fields(source)
    assert fields["_atom_site.label_atom_id"] == ["A1", "A 2"]
    assert fields["_atom_site.Cartn_x"] == ["0.0", "1.25"]
    with pytest.raises(ValueError, match="Partial row"):
        atom_site_fields(source.replace('2 "A 2" 1.25', '2 "A 2"'))


@pytest.mark.skipif(not RDKIT_AVAILABLE, reason="A usable native RDKit runtime is required")
def test_real_ester_template_and_atom_mapping():
    output = transform("CCOC(C)=O", TransformParameters(template="ester_hydrolysis"))
    assert output["status"] == "completed"
    assert {product["smiles"] for product in output["data"]["products"]} == {"CC(=O)O", "CCO"}
    assert all(product["atom_mapping"] for product in output["data"]["products"])
