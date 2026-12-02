"""Backup security and restoration checks use isolated, declared test data."""
import importlib.util
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import zipfile
import pytest
from cryptography.exceptions import InvalidTag

spec = importlib.util.spec_from_file_location("nexus_backup", Path(__file__).resolve().parents[2] / "scripts/backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)
KEY = backup.encryption_key("MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")


def test_streamed_archive_roundtrip_is_authenticated(tmp_path):
    source, encrypted, restored = (tmp_path / name for name in ["plain.zip", "snapshot.nxb", "restored.zip"])
    content = b"declared-backup-test-content" * 120000
    source.write_bytes(content)
    backup.encrypt_file(source, encrypted, KEY)
    assert b"declared-backup-test-content" not in encrypted.read_bytes()
    backup.decrypt_file(encrypted, restored, KEY)
    assert restored.read_bytes() == content
    with pytest.raises(ValueError, match="new destination"):
        backup.decrypt_file(encrypted, restored, KEY)


@pytest.mark.parametrize("wrong_key", [False, True])
def test_invalid_authentication_never_publishes_plaintext(tmp_path, wrong_key):
    source, encrypted, restored = (tmp_path / name for name in ["plain.zip", "snapshot.nxb", "restored.zip"])
    source.write_bytes(b"declared-secret-fixture" * 1000)
    backup.encrypt_file(source, encrypted, KEY)
    key = KEY
    if wrong_key:
        key = bytes(value ^ 1 for value in KEY)
    else:
        content = bytearray(encrypted.read_bytes())
        content[-1] ^= 1
        encrypted.write_bytes(content)
    with pytest.raises(InvalidTag):
        backup.decrypt_file(encrypted, restored, key)
    assert not restored.exists()
    assert not list(tmp_path.glob("decrypt-*"))


@pytest.mark.parametrize("name", ["../escape", "C:/escape", "objects/../../../escape", "objects/file:stream"])
def test_archive_paths_cannot_escape_restoration(tmp_path, name):
    archive = tmp_path / "malicious.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(name, "declared-path-test")
    with pytest.raises(ValueError, match="invalid extraction path"):
        backup.extract_checked(archive, tmp_path / "destination")
    assert not (tmp_path / "escape").exists()


def test_duplicate_paths_and_expansion_limit_are_rejected(tmp_path, monkeypatch):
    archive = tmp_path / "duplicate.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("object", "first")
        output.writestr("OBJECT", "second")
    with pytest.raises(ValueError, match="duplicate"):
        backup.extract_checked(archive, tmp_path / "destination")
    monkeypatch.setattr(backup, "MAX_RESTORED_BYTES", 1)
    with pytest.raises(ValueError, match="size limit"):
        backup.extract_checked(archive, tmp_path / "destination")


def test_snapshot_restores_database_and_molecular_objects_without_touching_live_data(client, project_id, ethanol_mol, tmp_path, monkeypatch):
    client.post("/api/v1/molecules/upload", data={"project_id": project_id, "source_url": "development-fixture:backup"}, files={"file": ("ethanol.mol", ethanol_mol)})
    monkeypatch.setattr(backup, "configured_key", lambda: KEY)
    monkeypatch.setattr(backup, "BACKUPS", tmp_path / "backups")
    before = client.get("/api/v1/molecules").json()["total"]
    encrypted = backup.create_backup()
    restored = backup.restore_backup(encrypted)
    manifest = json.loads((restored / "manifest.json").read_text())
    assert manifest["objects"]
    backup.verify_objects(restored, manifest["objects"])
    with closing(sqlite3.connect(restored / "database.sqlite")) as db:
        assert db.execute("SELECT COUNT(*) FROM molecules").fetchone()[0] == before
    assert client.get("/api/v1/molecules").json()["total"] == before


def test_restoration_rejects_manifest_hash_mismatch_and_removes_staging(tmp_path, monkeypatch):
    database = tmp_path / "database.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.execute("CREATE TABLE fixture(value TEXT)")
        db.commit()
    archive = tmp_path / "fixture.zip"
    manifest = {"format": "nexus-backup-1", "database_kind": "sqlite", "objects": [],
                "database": {"file": "database.sqlite", "sha256": "0" * 64, "size": database.stat().st_size}}
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("manifest.json", json.dumps(manifest))
        output.write(database, "database.sqlite")
    encrypted = tmp_path / "fixture.nxb"
    backup.encrypt_file(archive, encrypted, KEY)
    monkeypatch.setattr(backup, "configured_key", lambda: KEY)
    monkeypatch.setattr(backup, "BACKUPS", tmp_path / "backups")
    with pytest.raises(ValueError, match="database integrity"):
        backup.restore_backup(encrypted)
    assert not list(backup.BACKUPS.glob("restored-*"))
