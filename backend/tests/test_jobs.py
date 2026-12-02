from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.database import SessionLocal
from app.jobs import claim_job, recover_jobs, run_claimed
from app.models import Job, Prediction


def submit(client, project_id, molecule, kind="descriptors", **extra):
    response = client.post("/api/v1/jobs", json={"project_id": project_id, "molecule_id": molecule["id"], "kind": kind, **extra})
    assert response.status_code == 202
    return response.json()


def test_durable_worker_records_unavailable_without_fake_predictions(client, project_id, molecule):
    job = submit(client, project_id, molecule)
    with SessionLocal() as db:
        job_id = claim_job(db, "test-worker")
    assert job_id == job["id"]
    run_claimed(job_id, "test-worker")
    result = client.get(f"/api/v1/jobs/{job_id}").json()
    assert result["status"] == "completed"
    assert result["output"]["status"] == "unavailable"
    assert result["output"]["predictions"] == []
    assert client.get("/api/v1/predictions").json()["items"] == []


def test_job_claim_is_exclusive_and_cancellation_persists(client, project_id, molecule):
    job = submit(client, project_id, molecule)
    with SessionLocal() as db:
        assert claim_job(db, "first-worker") == job["id"]
    with SessionLocal() as db:
        assert claim_job(db, "second-worker") is None
    assert client.post(f"/api/v1/jobs/{job['id']}/cancel").status_code == 200
    run_claimed(job["id"], "first-worker")
    assert client.get(f"/api/v1/jobs/{job['id']}").json()["status"] == "cancelled"


def test_queued_cancel_and_retry_states(client, project_id, molecule):
    job = submit(client, project_id, molecule)
    assert client.post(f"/api/v1/jobs/{job['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/v1/jobs/{job['id']}/retry").json()["status"] == "retrying"
    assert client.post(f"/api/v1/jobs/{job['id']}/retry").status_code == 409


def test_worker_lease_recovery_and_retry_limit(client, project_id, molecule):
    job = submit(client, project_id, molecule)
    with SessionLocal() as db:
        record = db.get(Job, job["id"])
        record.status = "running"; record.attempts = 1; record.lease_owner = "lost-worker"
        record.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()
        assert recover_jobs(db) == 1
        assert db.get(Job, job["id"]).status == "retrying"
        record = db.get(Job, job["id"]); record.status = "running"; record.attempts = record.max_attempts
        record.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10); db.commit()
        assert recover_jobs(db) == 1
        assert db.get(Job, job["id"]).status == "failed"


def test_job_idempotency(client, project_id, molecule):
    first = submit(client, project_id, molecule, idempotency_key="workflow-test-key")
    second = submit(client, project_id, molecule, idempotency_key="workflow-test-key")
    assert first["id"] == second["id"]


def test_cross_project_job_inputs_rejected(client, project_id, molecule):
    project = client.post("/api/v1/projects", json={"name": "Other test project"}).json()
    response = client.post("/api/v1/jobs", json={"project_id": project["id"], "molecule_id": molecule["id"], "kind": "descriptors"})
    assert response.status_code == 422


def test_public_download_job_reports_disabled_state(client, project_id, molecule):
    job = submit(client, project_id, molecule, kind="public_import")
    with SessionLocal() as db:
        job_id = claim_job(db, "source-test-worker")
    run_claimed(job_id, "source-test-worker")
    result = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert result["output"]["status"] == "unavailable"
    assert result["output"]["data"]["records"][0]["status"] == "unavailable"


def test_ranking_excludes_missing_safety_evidence(client, project_id, molecule):
    client.post("/api/v1/candidates", json={"project_id": project_id, "molecule_id": molecule["id"], "scientific_reason": "Ranking fixture with no scientific measurements."})
    job = submit(client, project_id, molecule, kind="ranking", parameters={"objectives": {"pIC50": "maximize"}, "hard_filters": {"herg": {"max": .3}}})
    with SessionLocal() as db:
        job_id = claim_job(db, "ranking-test-worker")
    run_claimed(job_id, "ranking-test-worker")
    result = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert result["output"]["data"]["pareto_front"] == []
    assert result["output"]["data"]["excluded"][0]["reasons"]


def test_active_learning_without_calibrated_uncertainty_is_unavailable(client, project_id, molecule):
    job = submit(client, project_id, molecule, kind="active_learning", parameters={"measurement_noise_variance": 1})
    with SessionLocal() as db:
        job_id = claim_job(db, "learning-test-worker")
    run_claimed(job_id, "learning-test-worker")
    result = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert result["output"]["status"] == "unavailable"
    assert result["output"]["data"]["recommendations"] == []
