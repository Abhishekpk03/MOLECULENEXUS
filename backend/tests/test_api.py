from datetime import datetime, timedelta, timezone
import json
import math
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import SessionLocal
from app.main import app
from app.models import ExperimentResult, Job, Molecule, Organisation, Prediction, Project, ProjectMember, User
from app.repository import current_molecule_version
from app.science.chemistry import RDKIT_AVAILABLE, parse_mol_coordinates, parse_pdb, profile_smiles
from app.science.selection import compare_observation, hard_filter, information_gain, pareto_front
from app.security import password_hash


def propose(client, project_id, molecule):
    response = client.post("/api/v1/experiments", json={"project_id": project_id, "molecule_id": molecule["id"], "name": "Development workflow validation",
        "property": "test_endpoint", "unit": "test_unit", "scientific_reason": "Exercise the approval and QC workflow using a declared test fixture.",
        "protocol": "Development fixture protocol. No real laboratory experiment is performed.", "risk": "Test data only."})
    assert response.status_code == 201, response.text
    return response.json()


def approve(client, experiment):
    response = client.post(f"/api/v1/experiments/{experiment['id']}/approval", json={"decision": "approved", "reason": "Explicit approval of the development workflow fixture.", "confirmed": True})
    assert response.status_code == 200, response.text


def test_seed_contains_15_source_entries_and_no_invented_values(client):
    response = client.get("/api/v1/molecules")
    assert response.status_code == 200
    assert response.json()["total"] == 15
    for molecule in response.json()["items"]:
        assert molecule["smiles"] is None
        assert molecule["molecular_weight"] is None
        assert molecule["status"] == "awaiting_source"
        assert molecule["source_url"].startswith("https://pubchem.ncbi.nlm.nih.gov/")
    assert client.get("/api/v1/predictions").json()["items"] == []


def test_authentication_required_and_password_private(client):
    with TestClient(app) as anonymous:
        assert anonymous.get("/api/v1/projects").status_code == 401
    profile = client.get("/api/v1/auth/me").json()
    assert "password_hash" not in profile["user"]
    assert "token_hash" not in profile["user"]
    assert "approve" in profile["permissions"]


def test_wrong_password_and_logout(client):
    assert client.post("/api/v1/auth/login", json={"email": "researcher@moleculens.local", "password": "invalid"}).status_code == 401
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_csrf_and_origin_enforced(client, project_id):
    headers = dict(client.headers)
    client.headers.pop("X-Nexus-CSRF")
    assert client.post("/api/v1/projects", json={"name": "Rejected request"}).status_code == 403
    client.headers.update(headers)
    assert client.post("/api/v1/projects", json={"name": "Rejected request"}, headers={"Origin": "https://untrusted.example"}).status_code == 403


def test_project_create_edit_and_detail(client):
    response = client.post("/api/v1/projects", json={"name": "New scientific programme", "disease_area": "Oncology", "description": "Public data evaluation."})
    assert response.status_code == 201
    project_id = response.json()["id"]
    assert client.patch(f"/api/v1/projects/{project_id}", json={"description": "Updated project hypothesis", "status": "paused"}).status_code == 200
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["description"] == "Updated project hypothesis"
    assert detail["members"][0]["role"] == "lead"
    assert detail["timeline"]


def test_cross_organisation_resource_isolation(client, project_id, molecule):
    with SessionLocal() as db:
        other_org = Organisation(name="Independent organisation")
        db.add(other_org); db.flush()
        other_user = User(organisation_id=other_org.id, email="other@example.test", name="Other Researcher", password_hash=password_hash("Other-Test-Password-2026!"), role="administrator")
        db.add(other_user); db.commit()
    with TestClient(app) as other:
        assert other.post("/api/v1/auth/login", json={"email": "other@example.test", "password": "Other-Test-Password-2026!"}).status_code == 200
        assert other.get(f"/api/v1/projects/{project_id}").status_code == 404
        assert other.get(f"/api/v1/molecules/{molecule['id']}").status_code == 404
        assert other.get("/api/v1/molecules").json()["total"] == 0


def test_project_membership_and_reviewer_permission(client, project_id, molecule):
    account = client.post("/api/v1/users", json={"email": "member@example.test", "name": "Project Researcher", "password": "Member-Test-Password-2026!", "role": "researcher"}).json()
    with TestClient(app) as member:
        member.post("/api/v1/auth/login", json={"email": "member@example.test", "password": "Member-Test-Password-2026!"})
        member.headers["X-Nexus-CSRF"] = member.cookies["nexus_csrf"]
        assert member.get(f"/api/v1/projects/{project_id}").status_code == 403
        assert member.get("/api/v1/molecules").json()["total"] == 0
        assert client.post(f"/api/v1/projects/{project_id}/members", json={"user_id": account["id"]}).status_code == 201
        assert member.get(f"/api/v1/projects/{project_id}").status_code == 200
        candidate = member.post("/api/v1/candidates", json={"project_id": project_id, "molecule_id": molecule["id"], "scientific_reason": "Test researcher nomination."}).json()
        assert member.post(f"/api/v1/candidates/{candidate['id']}/approval", json={"decision": "approved", "reason": "Researcher lacks reviewer permission.", "confirmed": True}).status_code == 403


def test_molecule_search_sort_and_pagination(client):
    assert client.get("/api/v1/molecules?q=erlotinib").json()["total"] == 1
    first = client.get("/api/v1/molecules?limit=5&page=1").json()
    second = client.get("/api/v1/molecules?limit=5&page=2").json()
    assert len(first["items"]) == 5
    assert len(second["items"]) == 5
    assert not {row["id"] for row in first["items"]} & {row["id"] for row in second["items"]}


def test_registry_id_navigation(client, molecule):
    detail = client.get(f"/api/v1/molecules/{molecule['registry_id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == molecule["id"]


def test_target_structure_unavailable_state(client, target):
    assert target["symbol"] == "EGFR"
    assert target["proteins"][0]["pdb_id"] == "1M17"
    response = client.get(f"/api/v1/proteins/{target['proteins'][0]['id']}/structure")
    assert response.json()["status"] == "unavailable"
    detail = client.get(f"/api/v1/targets/{target['id']}").json()
    assert detail["pockets"] == []
    assert detail["assays"] == []


def test_real_mol_file_upload_and_coordinate_export(client, project_id, ethanol_mol):
    response = client.post("/api/v1/molecules/upload", data={"project_id": project_id, "source_url": "development-fixture:ethanol"}, files={"file": ("ethanol.mol", ethanol_mol, "chemical/x-mdl-molfile")})
    assert response.status_code == 201, response.text
    molecule = response.json()["items"][0]
    structure = client.get(f"/api/v1/molecules/{molecule['id']}/structure").json()
    assert structure["status"] == "connected"
    assert structure["coordinates"]["atom_count"] == 3
    assert structure["coordinates"]["bonds"][1]["order"] == 1
    detail = client.get(f"/api/v1/molecules/{molecule['id']}").json()
    key = detail["versions"][0]["sdf_key"]
    exported = client.get(f"/api/v1/files/{key}?download=true")
    assert exported.status_code == 200
    assert b"M  END" in exported.content


def test_invalid_batch_upload_is_atomic(client, project_id, ethanol_mol):
    before = client.get("/api/v1/molecules").json()["total"]
    invalid = ethanol_mol + "\n$$$$\ncorrupt record\n$$$$\n"
    response = client.post("/api/v1/molecules/upload", data={"project_id": project_id, "source_url": "development-fixture"}, files={"file": ("batch.sdf", invalid)})
    assert response.status_code == 422
    assert client.get("/api/v1/molecules").json()["total"] == before


def test_unsafe_extension_and_empty_file_rejected(client, project_id):
    assert client.post("/api/v1/molecules/upload", data={"project_id": project_id}, files={"file": ("payload.exe", b"malformed")}).status_code == 422
    assert client.post("/api/v1/molecules/upload", data={"project_id": project_id}, files={"file": ("empty.smi", b"")}).status_code == 422


def test_molecular_versions_pin_candidate_and_job(client, project_id):
    initial = client.post("/api/v1/molecules", json={"project_id": project_id, "name": "Ethanol test identity", "smiles": "CCO", "source_url": "development-fixture"}).json()
    candidate = client.post("/api/v1/candidates", json={"project_id": project_id, "molecule_id": initial["id"], "scientific_reason": "Pin the first molecular version for testing."}).json()
    job = client.post("/api/v1/jobs", json={"project_id": project_id, "molecule_id": initial["id"], "kind": "descriptors"}).json()
    modified = client.post(f"/api/v1/molecules/{initial['id']}/versions", json={"smiles": "CCCO", "reason": "Test version change to the real propanol connectivity."}).json()
    assert modified["version"] == 2
    detail = client.get(f"/api/v1/molecules/{initial['id']}").json()
    assert len(detail["versions"]) == 2
    assert candidate["molecule_version_id"] != modified["id"]
    assert job["input"]["molecule_version_id"] == candidate["molecule_version_id"]


def test_router_persists_reasons_without_fabrication(client, project_id, molecule, target):
    response = client.post("/api/v1/router/decisions", json={"project_id": project_id, "molecule_id": molecule["id"], "target_id": target["id"], "property": "pIC50"})
    assert response.status_code == 201
    decision = response.json()
    assert decision["selected_model_version_id"] is None
    assert decision["evidence"]["uncertainty"] is None
    assert decision["evidence"]["candidates"][0]["reasons"]
    assert client.get("/api/v1/router/decisions").json()["items"][0]["id"] == decision["id"]


def test_explicit_candidate_confirmation_and_duplicate(client, project_id, molecule):
    payload = {"project_id": project_id, "molecule_id": molecule["id"], "scientific_reason": "Source-aware development candidate review."}
    candidate = client.post("/api/v1/candidates", json=payload).json()
    assert client.post("/api/v1/candidates", json=payload).json()["id"] == candidate["id"]
    endpoint = f"/api/v1/candidates/{candidate['id']}/approval"
    assert client.post(endpoint, json={"decision": "approved", "reason": "Reviewer rationale recorded.", "confirmed": False}).status_code == 422
    assert client.post(endpoint, json={"decision": "approved", "reason": "Reviewer rationale recorded.", "confirmed": True}).status_code == 200
    assert client.post(endpoint, json={"decision": "approved", "reason": "Duplicate approval must be rejected.", "confirmed": True}).status_code == 409


def test_experiment_approval_results_qc_feedback_and_report(client, project_id, molecule):
    experiment = propose(client, project_id, molecule)
    endpoint = f"/api/v1/experiments/{experiment['id']}/results"
    fixture = {"value": 1.25, "unit": "test_unit", "source_identifier": "declared-test-record-001", "evidence_kind": "development_fixture"}
    assert client.post(endpoint, json=fixture).status_code == 409
    approve(client, experiment)
    result = client.post(endpoint, json=fixture)
    assert result.status_code == 201, result.text
    assert result.json()["quality_status"] == "pending_review"
    reviewed = client.post(f"/api/v1/results/{result.json()['id']}/qc", json={"quality_status": "accepted", "reason": "Declared fixture passes workflow quality checks."})
    assert reviewed.status_code == 200
    assert reviewed.json()["comparison"]["error"] is None
    feedback = client.get("/api/v1/feedback").json()["items"][0]
    assert feedback["status"] == "development_fixture"
    assert client.post(f"/api/v1/feedback/{feedback['id']}/review", json={"action": "request_recalibration", "reason": "Fixture cannot recalibrate a model."}).status_code == 422
    report = client.post("/api/v1/reports", json={"project_id": project_id, "name": "Workflow evidence snapshot", "format": "json"}).json()
    exported = client.get(f"/api/v1/reports/{report['id']}/download")
    assert exported.status_code == 200
    assert exported.json()["snapshot"]["results"][0]["validation_status"] == "development_fixture"


def test_result_units_and_replicates_enforced(client, project_id, molecule):
    experiment = propose(client, project_id, molecule); approve(client, experiment)
    endpoint = f"/api/v1/experiments/{experiment['id']}/results"
    assert client.post(endpoint, json={"value": 1, "unit": "wrong_unit", "source_identifier": "test-record"}).status_code == 422
    body = {"value": 1, "unit": "test_unit", "source_identifier": "test-record", "evidence_kind": "development_fixture"}
    assert client.post(endpoint, json=body).status_code == 201
    assert client.post(endpoint, json=body).status_code == 409


def test_experiment_start_requires_approval_and_confirmation(client, project_id, molecule):
    experiment = propose(client, project_id, molecule)
    endpoint = f"/api/v1/experiments/{experiment['id']}/status"
    body = {"status": "running", "reason": "Record test execution state.", "confirmed": True}
    assert client.patch(endpoint, json=body).status_code == 409
    approve(client, experiment)
    assert client.patch(endpoint, json={**body, "confirmed": False}).status_code == 422
    assert client.patch(endpoint, json=body).status_code == 200


def test_reaction_persistence_does_not_infer_yield(client, project_id):
    response = client.post("/api/v1/reactions", json={"project_id": project_id, "name": "Development chemistry record", "reactants": ["CCO"], "source_url": "development-fixture"})
    assert response.status_code == 201
    reaction = client.get("/api/v1/reactions").json()["items"][0]
    assert reaction["products"] == []
    assert reaction["evidence"] == {}
    assert reaction["temperature_c"] is None


def test_report_html_escapes_content_and_snapshot_is_immutable(client, project_id):
    client.patch(f"/api/v1/projects/{project_id}", json={"name": "<script>alert(1)</script> scientific programme"})
    report = client.post("/api/v1/reports", json={"project_id": project_id, "name": "Escaping test report", "format": "html"}).json()
    content = client.get(f"/api/v1/reports/{report['id']}/download").text
    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;" in content
    client.patch(f"/api/v1/projects/{project_id}", json={"name": "Changed after report"})
    snapshot = client.get(f"/api/v1/reports/{report['id']}/snapshot").json()
    assert snapshot["snapshot"]["project"]["name"].startswith("<script>")


def test_report_csv_export_headers_and_injection_protection(client, project_id):
    from app.api.governance import safe_cell
    assert safe_cell("=SUM(A1)").startswith("'")
    assert safe_cell(-1.25) == "-1.25"
    report = client.post("/api/v1/reports", json={"project_id": project_id, "name": "CSV evidence report", "format": "csv"}).json()
    exported = client.get(f"/api/v1/reports/{report['id']}/download")
    assert exported.status_code == 200
    assert "model_version" in exported.text
    assert "snapshot_sha256" in exported.text


def test_preferences_persist_and_unknown_fields_rejected(client):
    assert client.patch("/api/v1/auth/preferences", json={"density": "compact", "reduced_motion": True}).status_code == 200
    assert client.get("/api/v1/auth/me").json()["user"]["preferences"]["density"] == "compact"
    assert client.post("/api/v1/projects", json={"name": "Rejected schema", "admin": True}).status_code == 422


def test_audit_hash_chain_and_provenance_integrity(client, project_id, molecule):
    client.patch(f"/api/v1/molecules/{molecule['id']}", json={"tags": ["Reviewed source"]})
    assert client.get("/api/v1/governance/audit/verify").json()["valid"] is True
    detail = client.get(f"/api/v1/molecules/{molecule['id']}").json()
    assert detail["provenance"]["source_identifier"]
    assert detail["provenance"]["workflow_version"]
    assert detail["provenance"]["user_id"]


def test_openapi_documents_all_service_and_workflow_boundaries(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/v1/science/{service}" in paths
    assert "/api/v1/experiments/{experiment_id}/approval" in paths
    assert "/api/v1/feedback/{feedback_id}/review" in paths
    assert "/api/v1/reports/{report_id}/download" in paths


def test_capabilities_are_explicit_and_future_scope_is_honest(client):
    capabilities = client.get("/api/v1/capabilities").json()["items"]
    statuses = {"CONNECTED", "SIMULATED FOR DEVELOPMENT", "AWAITING CREDENTIALS", "AWAITING SCIENTIFIC VALIDATION", "BLOCKED", "FUTURE SCOPE"}
    assert all(capability["status"] in statuses for capability in capabilities)
    assert next(capability for capability in capabilities if capability["service"] == "robotics")["status"] == "FUTURE SCOPE"


def test_chemical_geometry_parser(ethanol_mol):
    parsed = parse_mol_coordinates(ethanol_mol)
    assert parsed["atom_count"] == 3
    assert parsed["dimension"] == "3D"
    assert parsed["atoms"][2]["z"] == .2


def test_scientific_selection_algorithms_use_real_input_values():
    points = [{"id": "a", "activity": 7, "risk": .2}, {"id": "b", "activity": 6, "risk": .4}, {"id": "c", "activity": 8, "risk": .5}, {"id": "missing", "activity": None, "risk": 0}]
    assert set(pareto_front(points, {"activity": "maximize", "risk": "minimize"})) == {"a", "c"}
    assert hard_filter(points[-1], {"activity": {"min": 5}})[0] is False
    assert hard_filter(points[0], {"risk": {"max": .3}})[0] is True
    assert information_gain(None, 1, True) is None
    assert information_gain(1, 1, False) is None
    assert information_gain(1, 1, True) == .5 * math.log(2)


def test_comparison_rejects_unaccepted_qc_and_incompatible_units():
    assert compare_observation(1, 2, "nM", "µM", "accepted")["error"] is None
    assert compare_observation(1, 2, "nM", "nM", "pending_review")["error"] is None
    assert compare_observation(1, 2, "nM", "nM", "accepted")["error"] == 1


@pytest.mark.skipif(not RDKIT_AVAILABLE, reason="RDKit wheel unavailable in the offline environment")
def test_rdkit_scientific_calculation_reference():
    profile = profile_smiles("CCO")
    assert profile["formula"] == "C2H6O"
    assert abs(profile["molecular_weight"] - 46.069) < .02
    assert profile["inchikey"] == "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"
