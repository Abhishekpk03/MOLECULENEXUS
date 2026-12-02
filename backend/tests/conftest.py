import os
import shutil
from pathlib import Path
from uuid import uuid4
import pytest


workspace = Path(__file__).resolve().parents[2]
test_root = workspace / "runtime" / "api-tests"
test_root.mkdir(parents=True, exist_ok=True)
os.environ["NEXUS_DATABASE_URL"] = "sqlite:///" + (test_root / "test.db").as_posix()
os.environ["NEXUS_STORAGE_PATH"] = str(test_root / "objects")
os.environ["NEXUS_EMBEDDED_WORKER"] = "false"
os.environ["NEXUS_BOOTSTRAP_PASSWORD"] = "Test-Only-Nexus-2026!"
os.environ["NEXUS_BOOTSTRAP_EMAIL"] = "researcher@moleculens.local"
os.environ["NEXUS_ENABLE_PUBLIC_DOWNLOADS"] = "false"
os.environ["NEXUS_ENVIRONMENT"] = "development"
os.environ["NEXUS_RDKIT_WASM_URL"] = ""
os.environ["NEXUS_ASSISTANT_PROVIDER"] = "local"
os.environ["NEXUS_SCIENTIFIC_ADAPTER_URL"] = ""

from fastapi.testclient import TestClient
from app.database import Base, SessionLocal, engine
from app.main import app, request_windows
from app.seed import seed


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    request_windows.clear()
    seed()
    with TestClient(app) as test_client:
        response = test_client.post("/api/v1/auth/login", json={"email": "researcher@moleculens.local", "password": "Test-Only-Nexus-2026!"})
        assert response.status_code == 200
        test_client.headers["X-Nexus-CSRF"] = test_client.cookies["nexus_csrf"]
        yield test_client


@pytest.fixture
def project_id(client):
    return client.get("/api/v1/projects").json()["items"][0]["id"]


@pytest.fixture
def molecule(client):
    return client.get("/api/v1/molecules").json()["items"][0]


@pytest.fixture
def target(client):
    return client.get("/api/v1/targets").json()["items"][0]


@pytest.fixture
def ethanol_mol():
    # Coordinate fixture for the real C-C-O connectivity, deliberately labelled as a development fixture.
    return """Ethanol coordinate test fixture
  Nexus    3D

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.5000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.0000    1.3000    0.2000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  1  0  0  0  0
M  END
"""


@pytest.fixture
def tmp_path():
    """Keep test scratch files within this workspace in restricted Windows hosts."""
    temporary_root = (test_root / "temporary").resolve()
    temporary_root.mkdir(exist_ok=True)
    path = (temporary_root / f"test-{uuid4().hex}").resolve()
    path.mkdir()
    try:
        yield path
    finally:
        if path != temporary_root and path.is_relative_to(temporary_root):
            shutil.rmtree(path)
