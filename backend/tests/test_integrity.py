import json
import pytest
from sqlalchemy import select
from cryptography.fernet import Fernet
from app.config import get_settings
from app.database import SessionLocal
from app.models import Candidate, IntegrationSecret, ModelVersion, MoleculeVersion, Prediction, User
from app.science.chemistry import parse_mol_coordinates
from app.science.graphics import validate_graphics


def test_encrypted_secrets_are_never_returned(client):
    response = client.post("/api/v1/settings/secrets", json={"service": "scientific-adapter", "value": "declared-development-test-credential"})
    assert response.status_code == 201
    assert "declared-development-test-credential" not in response.text
    with SessionLocal() as db:
        stored = db.scalar(select(IntegrationSecret))
        assert stored.encrypted_value != "declared-development-test-credential"
        assert Fernet(get_settings().secrets_key.encode()).decrypt(stored.encrypted_value.encode()).decode() == "declared-development-test-credential"


def test_conflicting_idempotency_input_is_rejected(client, project_id, molecule):
    body = {"project_id": project_id, "molecule_id": molecule["id"], "kind": "descriptors", "idempotency_key": "conflict-test"}
    assert client.post("/api/v1/jobs", json=body).status_code == 202
    assert client.post("/api/v1/jobs", json={**body, "kind": "toxicity"}).status_code == 409


def test_historical_versions_can_be_selected_explicitly(client, project_id):
    molecule = client.post("/api/v1/molecules", json={"project_id": project_id, "name": "Version selection fixture", "smiles": "CCO", "source_url": "development-fixture"}).json()
    second = client.post(f"/api/v1/molecules/{molecule['id']}/versions", json={"smiles": "CCCO", "reason": "Declared chemical-connectivity version fixture."}).json()
    candidate = client.post("/api/v1/candidates", json={"project_id": project_id, "molecule_id": molecule["id"], "molecule_version": 1, "scientific_reason": "Select the historical fixture for review."}).json()
    job = client.post("/api/v1/jobs", json={"project_id": project_id, "molecule_id": molecule["id"], "molecule_version": 1, "kind": "descriptors"}).json()
    assert candidate["molecule_version_id"] == job["input"]["molecule_version_id"]
    assert candidate["molecule_version_id"] != second["id"]


def test_blank_mol_title_and_complete_sdf_export(client, project_id, ethanol_mol):
    content = "\n" + ethanol_mol.split("\n", 1)[1]
    response = client.post("/api/v1/molecules/upload", data={"project_id": project_id, "source_url": "development-fixture"}, files={"file": ("untitled.mol", content)})
    assert response.status_code == 201
    molecule = response.json()["items"][0]
    detail = client.get(f"/api/v1/molecules/{molecule['id']}").json()
    exported = client.get("/api/v1/files/" + detail["versions"][0]["sdf_key"])
    assert "$$$$" in exported.text


def test_result_csv_upload_is_atomic_and_source_linked(client, project_id, molecule):
    from test_api import propose, approve
    experiment = propose(client, project_id, molecule)
    approve(client, experiment)
    endpoint = f"/api/v1/experiments/{experiment['id']}/results/upload"
    invalid = "value,unit,replicate\n1.25,test_unit,1\n1.5,wrong_unit,2\n"
    assert client.post(endpoint, data={"source_identifier": "development-record", "evidence_kind": "development_fixture"}, files={"file": ("result.csv", invalid)}).status_code == 422
    assert client.get("/api/v1/experiments").json()["items"][0]["results"] == []
    valid = "value,unit,replicate,notes\n1.25,test_unit,1,Declared fixture\n1.5,test_unit,2,Declared fixture\n"
    response = client.post(endpoint, data={"source_identifier": "development-record", "evidence_kind": "development_fixture"}, files={"file": ("result.csv", valid)})
    assert response.status_code == 201
    assert response.json()["total"] == 2
    assert all(result["instrument_key"] for result in response.json()["items"])


def test_overlay_atom_mapping_rejects_out_of_range_indices(ethanol_mol):
    coordinates = parse_mol_coordinates(ethanol_mol)
    valid = {"atom_overlays": [{"kind": "uncertainty", "values": {"1": .2, "2": .3}, "coordinate_sha256": "declared-test-hash", "method": "Declared fixture", "unit": "test_unit"}]}
    validate_graphics(valid, coordinates)
    invalid = {"atom_overlays": [{**valid["atom_overlays"][0], "values": {"999": .2}}]}
    with pytest.raises(Exception):
        validate_graphics(invalid, coordinates)


def test_overlay_and_contact_availability_remains_honest(client, molecule):
    response = client.get(f"/api/v1/molecules/{molecule['id']}/graphics")
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["overlays"] == []
    assert response.json()["interactions"] == []


def test_model_registration_requires_scientific_review(client, project_id):
    dataset = client.post("/api/v1/datasets", json={"project_id": project_id, "name": "Declared fixture dataset", "version": "fixture-1", "source_url": "development-fixture:dataset", "license": "Development fixture only"}).json()
    model = next(model for model in client.get("/api/v1/models").json()["items"] if model["service"] == "activity")
    response = client.post(f"/api/v1/models/{model['id']}/versions", json={"version": "fixture-model-1", "dataset_id": dataset["id"], "validation": {}, "calibration": {}, "applicability": {}, "source_url": "development-fixture:model"})
    assert response.status_code == 201
    version = response.json()
    assert version["deployment_status"] == "awaiting_review"
    assert client.post(f"/api/v1/model-versions/{version['id']}/connect").status_code == 409
    assert client.post(f"/api/v1/model-versions/{version['id']}/review", json={"decision": "approved", "confirmed": True, "reason": "Missing evidence must prevent approval."}).status_code == 422


def prediction_fixture(db, molecule, version_id, model_version_id, target_id, **overrides):
    """Artificial records exercise scope rules only; they are never public benchmark evidence."""
    record = Prediction(organisation_id=molecule["organisation_id"], project_id=molecule["project_id"], molecule_id=molecule["id"],
        molecule_version_id=version_id, model_version_id=model_version_id, target_id=target_id, property="pIC50", value=7.0, unit="unitless",
        model_name="Declared isolated test fixture", model_version="fixture-1", dataset_source="development-fixture", dataset_version="fixture-1",
        recommended_action="Test fixture only", status="completed", validation_status="computational_prediction", ood_status="in_domain",
        calibration_status="validated", uncertainty=.2, uncertainty_method="standard_deviation")
    for key, value in overrides.items():
        setattr(record, key, value)
    db.add(record)
    db.flush()
    return record


def test_portfolio_scope_rejects_wrong_units_targets_fixtures_and_obsolete_ranks(client, project_id, molecule, target):
    from app.jobs import rank_candidates
    other_target = client.post("/api/v1/targets", json={"project_id": project_id, "name": "Declared target fixture", "symbol": "QA"}).json()
    candidate = client.post("/api/v1/candidates", json={"project_id": project_id, "molecule_id": molecule["id"], "scientific_reason": "Isolated scope-rule verification."}).json()
    model = next(item for item in client.get("/api/v1/models").json()["items"] if item["service"] == "activity")
    with SessionLocal() as db:
        model_version = db.get(ModelVersion, model["versions"][0]["id"])
        model_version.validation_status = "scientifically_validated"
        model_version.calibration = {"status": "validated"}
        correct = prediction_fixture(db, molecule, candidate["molecule_version_id"], model_version.id, target["id"])
        prediction_fixture(db, molecule, candidate["molecule_version_id"], model_version.id, target["id"], unit="nM", value=7000.)
        prediction_fixture(db, molecule, candidate["molecule_version_id"], model_version.id, other_target["id"], value=10.)
        prediction_fixture(db, molecule, candidate["molecule_version_id"], model_version.id, target["id"], value=99., validation_status="development_fixture")
        user = db.scalar(select(User))
        output = rank_candidates(db, user, project_id, {"objectives": {"pIC50": "maximize"}, "objective_units": {"pIC50": "unitless"}}, target["id"])
        assert output["data"]["points"][0]["pIC50"] == 7.0
        assert output["data"]["points"][0]["evidence_references"]["pIC50"]["prediction_id"] == correct.id
        assert db.get(Candidate, candidate["id"]).rank == 1
        output = rank_candidates(db, user, project_id, {"objectives": {"pIC50": "maximize"}, "objective_units": {"pIC50": "missing-unit"}}, target["id"])
        assert not output["data"]["pareto_front"]
        assert db.get(Candidate, candidate["id"]).rank is None


def test_active_learning_requires_matching_target_and_deduplicates_observations(client, project_id, molecule, target):
    from app.jobs import active_learning
    version_id = client.get(f"/api/v1/molecules/{molecule['id']}").json()["versions"][0]["id"]
    model = next(item for item in client.get("/api/v1/models").json()["items"] if item["service"] == "activity")
    with SessionLocal() as db:
        model_version = db.get(ModelVersion, model["versions"][0]["id"])
        model_version.validation_status = "scientifically_validated"
        model_version.calibration = {"status": "validated"}
        prediction_fixture(db, molecule, version_id, model_version.id, target["id"])
        prediction_fixture(db, molecule, version_id, model_version.id, target["id"])
        user = db.scalar(select(User))
        parameters = {"property": "pIC50", "measurement_unit": "unitless", "measurement_noise_variance": .1}
        assert len(active_learning(db, user, project_id, parameters, target["id"])["data"]["recommendations"]) == 1
        assert not active_learning(db, user, project_id, parameters)["data"]["recommendations"]


def test_experiment_can_pin_a_historical_prediction_after_a_molecular_edit(client, project_id, target):
    molecule = client.post("/api/v1/molecules", json={"project_id": project_id, "name": "Historical test fixture", "smiles": "CCO", "source_url": "development-fixture"}).json()
    version_id = client.get(f"/api/v1/molecules/{molecule['id']}").json()["versions"][0]["id"]
    with SessionLocal() as db:
        prediction = prediction_fixture(db, molecule, version_id, None, target["id"], validation_status="development_fixture")
        prediction_id = prediction.id
        db.commit()
    client.post(f"/api/v1/molecules/{molecule['id']}/versions", json={"smiles": "CCCO", "reason": "Declared historical-version test fixture."})
    response = client.post("/api/v1/experiments", json={"project_id": project_id, "molecule_id": molecule["id"], "target_id": target["id"],
        "prediction_id": prediction_id, "name": "Historical prediction validation fixture", "property": "pIC50", "unit": "unitless",
        "scientific_reason": "Isolated historical-version workflow verification.", "protocol": "Declared test protocol without laboratory execution."})
    assert response.status_code == 201
    assert response.json()["molecule_version_id"] == version_id


def test_report_exports_keep_full_prediction_contract(client, project_id, molecule):
    import csv
    import io
    version_id = client.get(f"/api/v1/molecules/{molecule['id']}").json()["versions"][0]["id"]
    with SessionLocal() as db:
        prediction_fixture(db, molecule, version_id, None, None, validation_status="development_fixture")
        db.commit()
    for format in ["html", "csv"]:
        report = client.post("/api/v1/reports", json={"project_id": project_id, "name": "Declared export-contract fixture", "format": format}).json()
        response = client.get(f"/api/v1/reports/{report['id']}/download")
        assert response.status_code == 200
        if format == "csv":
            rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
            for field in ["confidence", "uncertainty_method", "model_disagreement", "recommended_action", "created_at", "dataset_source", "dataset_version", "provenance_id"]:
                assert field in rows[0]
            assert rows[0]["validation_status"] == "development_fixture"
        else:
            for field in ["Confidence", "Uncertainty", "Model version", "Dataset source", "Applicability / OOD", "Calibration", "Model disagreement", "Timestamp", "Next recommended action"]:
                assert field in response.text


def test_report_pins_job_inputs_and_lifecycle_before_later_cancellation(client, project_id, molecule):
    job = client.post("/api/v1/jobs", json={"project_id": project_id, "molecule_id": molecule["id"], "kind": "solubility", "parameters": {"declared_context": "isolated-fixture"}}).json()
    report = client.post("/api/v1/reports", json={"project_id": project_id, "name": "Immutable job snapshot fixture", "format": "json"}).json()
    client.post(f"/api/v1/jobs/{job['id']}/cancel")
    snapshot = client.get(f"/api/v1/reports/{report['id']}/snapshot").json()["snapshot"]
    assert snapshot["jobs"][0]["status"] == "queued"
    assert snapshot["jobs"][0]["input"] == job["input"]
    assert snapshot["audit_events"]
    assert "feedback" in snapshot and "uncertainty" in snapshot


def test_new_project_can_register_its_own_model_dataset_and_version(client):
    project = client.post("/api/v1/projects", json={"name": "Independent model registration fixture"}).json()
    body = {"project_id": project["id"], "name": "Declared model family fixture", "family": "Test fixture", "service": "activity",
            "supported_properties": ["pIC50"], "source_url": "development-fixture:model"}
    response = client.post("/api/v1/models", json=body)
    assert response.status_code == 201
    model = response.json()
    dataset = client.post("/api/v1/datasets", json={"project_id": project["id"], "name": "Declared dataset fixture", "version": "fixture-1", "source_url": "development-fixture:dataset", "license": "Test fixture only"}).json()
    version = client.post(f"/api/v1/models/{model['id']}/versions", json={"version": "fixture-1", "dataset_id": dataset["id"], "validation": {}, "calibration": {}, "applicability": {}, "source_url": "development-fixture:validation"})
    assert version.status_code == 201 and version.json()["deployment_status"] == "awaiting_review"
    with SessionLocal() as db:
        db.scalar(select(User)).role = "researcher"
        db.commit()
    assert client.post("/api/v1/models", json=body).status_code == 403
