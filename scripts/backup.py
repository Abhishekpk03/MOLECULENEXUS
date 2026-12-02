"""Create encrypted database/object snapshots and restore into an isolated folder."""
import argparse
import base64
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
from uuid import uuid4
import zipfile
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "runtime" / "backups"
MAGIC = b"NEXUS_BACKUP_1\x00"
MAX_RESTORED_BYTES = 20 * 1024**3


def encryption_key(encoded: str) -> bytes:
    raw = base64.b64decode(encoded, altchars=b"-_", validate=True)
    if len(raw) != 32:
        raise ValueError("A 32-byte encoded secret is required for backup encryption.")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"moleculens-backup-v1").derive(raw)


def encrypt_file(source: Path, destination: Path, key: bytes) -> None:
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(MAGIC)
    with source.open("rb") as reader, destination.open("xb") as writer:
        writer.write(MAGIC + nonce)
        while chunk := reader.read(1024 * 1024):
            writer.write(encryptor.update(chunk))
        writer.write(encryptor.finalize())
        writer.write(encryptor.tag)


def decrypt_file(source: Path, destination: Path, key: bytes) -> None:
    if destination.exists():
        raise ValueError("Decryption must use a new destination.")
    size = source.stat().st_size
    if size < len(MAGIC) + 12 + 16:
        raise ValueError("The encrypted archive is truncated.")
    temporary = None
    try:
        with source.open("rb") as reader:
            if reader.read(len(MAGIC)) != MAGIC:
                raise ValueError("The archive header is invalid.")
            nonce = reader.read(12)
            reader.seek(-16, 2)
            tag = reader.read(16)
            reader.seek(len(MAGIC) + 12)
            decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
            decryptor.authenticate_additional_data(MAGIC)
            remaining = size - len(MAGIC) - 12 - 16
            with tempfile.NamedTemporaryFile(prefix="decrypt-", dir=destination.parent, delete=False) as writer:
                temporary = Path(writer.name)
                while remaining:
                    chunk = reader.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("The encrypted archive is truncated.")
                    remaining -= len(chunk)
                    writer.write(decryptor.update(chunk))
                writer.write(decryptor.finalize())
            # Publish plaintext only after the GCM authentication tag has been verified.
            os.replace(temporary, destination)
            temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def contained_path(root: Path, name: str) -> Path:
    windows = PureWindowsPath(name)
    parts = PurePosixPath(name.replace("\\", "/")).parts
    if not parts or windows.drive or windows.is_absolute() or name.startswith("/") or any(
        part in {"..", "."} or ":" in part or "\x00" in part or part.rstrip(" .") != part for part in parts
    ):
        raise ValueError("The archive contains an invalid extraction path.")
    target = root.joinpath(*parts).resolve()
    if not target.is_relative_to(root.resolve()) or target == root.resolve():
        raise ValueError("The archive contains an invalid extraction path.")
    return target


def extract_checked(archive: Path, destination: Path) -> None:
    with zipfile.ZipFile(archive) as contents:
        members = contents.infolist()
        if len(members) > 100000 or sum(member.file_size for member in members) > MAX_RESTORED_BYTES:
            raise ValueError("The archive exceeds the restoration size limit.")
        seen = set()
        for member in members:
            target = contained_path(destination, member.filename.rstrip("/"))
            if stat.S_ISLNK(member.external_attr >> 16) or str(target).casefold() in seen:
                raise ValueError("Symlinks and duplicate archive paths are not supported.")
            seen.add(str(target).casefold())
        for member in members:
            target = contained_path(destination, member.filename.rstrip("/"))
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with contents.open(member) as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer, 1024 * 1024)


def configured_key() -> bytes:
    sys.path.insert(0, str(ROOT / "backend"))
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if (ROOT / "backend").exists():
        os.chdir(ROOT / "backend")
    from app.config import get_settings
    return encryption_key(get_settings().secrets_key)


def copy_objects(destination: Path, records: list[dict] | None = None) -> list[dict]:
    from app.database import SessionLocal
    from app.models import StoredObject
    from app.storage import storage
    from sqlalchemy import select
    if records is None:
        with SessionLocal() as db:
            records = [{"key": record.key, "sha256": record.sha256, "size": record.size} for record in db.scalars(select(StoredObject))]
    for record in records:
        target = contained_path(destination / "objects", record["key"])
        content = storage.read(record["key"])
        if hashlib.sha256(content).hexdigest() != record["sha256"] or len(content) != record["size"]:
            raise ValueError("An object failed its content integrity check.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return records


def verify_objects(destination: Path, records: list[dict]) -> None:
    for record in records:
        target = contained_path(destination / "objects", record["key"])
        if not target.is_file() or target.stat().st_size != record["size"] or file_hash(target) != record["sha256"]:
            raise ValueError("Restored object integrity check failed.")


def staging_directory(prefix: str) -> Path:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    root = BACKUPS.resolve()
    stage = (root / f"{prefix}-{uuid4().hex}").resolve()
    if stage.parent != root:
        raise ValueError("Staging must stay in the backup directory.")
    # Windows inherits the backup directory ACL. POSIX scratch directories are owner-only.
    stage.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    return stage


def create_backup(docker: bool = False) -> Path:
    key = configured_key()
    staging = staging_directory("snapshot")
    try:
        if docker:
            with (staging / "database.dump").open("wb") as output:
                subprocess.run(["docker", "compose", "exec", "-T", "db", "pg_dump", "-U", "nexus", "-Fc", "nexus"], cwd=ROOT, stdout=output, check=True)
            with (staging / "objects.zip").open("wb") as output:
                subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "scripts/backup.py", "--objects-stdout"], cwd=ROOT, stdout=output, check=True)
            files = []
            database_kind = "postgresql-custom-dump"
        else:
            from app.config import get_settings
            from sqlalchemy.engine import make_url
            url = make_url(get_settings().database_url)
            if url.get_backend_name() != "sqlite":
                raise ValueError("Use --docker for the deployed PostgreSQL database.")
            with closing(sqlite3.connect(url.database)) as source, closing(sqlite3.connect(staging / "database.sqlite")) as destination:
                source.backup(destination)
                destination.row_factory = sqlite3.Row
                records = [dict(row) for row in destination.execute("SELECT key, sha256, size FROM stored_objects")]
            files = copy_objects(staging, records)
            database_kind = "sqlite"
        database_file = staging / ("database.dump" if docker else "database.sqlite")
        manifest = {"format": "nexus-backup-1", "timestamp": datetime.now(timezone.utc).isoformat(), "database_kind": database_kind, "objects": files,
                    "database": {"file": database_file.name, "sha256": file_hash(database_file), "size": database_file.stat().st_size}}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        archive = staging / "snapshot.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
            for file in staging.rglob("*"):
                if file.is_file() and file != archive:
                    output.write(file, file.relative_to(staging).as_posix())
        result = BACKUPS / (datetime.now(timezone.utc).strftime("nexus-%Y%m%d-%H%M%S-%f") + ".nxb")
        encrypt_file(archive, result, key)
        return result
    finally:
        if staging.resolve().is_relative_to(BACKUPS.resolve()):
            shutil.rmtree(staging)


def restore_backup(archive: Path) -> Path:
    key = configured_key()
    destination = staging_directory("restored")
    try:
        plain = destination / "snapshot.zip"
        decrypt_file(archive, plain, key)
        extract_checked(plain, destination)
        manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("format") != "nexus-backup-1" or manifest.get("database_kind") not in {"sqlite", "postgresql-custom-dump"}:
            raise ValueError("This snapshot format is unsupported.")
        database = manifest["database"]
        database_path = contained_path(destination, database["file"])
        if database_path.stat().st_size != database["size"] or file_hash(database_path) != database["sha256"]:
            raise ValueError("Restored database integrity check failed.")
        if manifest["database_kind"] == "sqlite":
            with closing(sqlite3.connect(database_path)) as connection:
                if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("The restored SQLite database failed its integrity check.")
        nested = destination / "objects.zip"
        if nested.exists():
            object_root = destination / "object-snapshot"
            extract_checked(nested, object_root)
            records = json.loads((object_root / "manifest.json").read_text(encoding="utf-8"))["objects"]
            verify_objects(object_root, records)
        verify_objects(destination, manifest["objects"])
        plain.unlink()
        return destination
    except Exception:
        if destination.is_relative_to(BACKUPS.resolve()):
            shutil.rmtree(destination)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker", action="store_true")
    parser.add_argument("--restore", type=Path)
    parser.add_argument("--objects-stdout", action="store_true")
    arguments = parser.parse_args()
    if arguments.objects_stdout:
        configured_key()
        staging = staging_directory("objects")
        try:
            if not staging.is_relative_to(BACKUPS.resolve()):
                raise ValueError("Invalid object staging directory.")
            files = copy_objects(staging)
            with zipfile.ZipFile(sys.stdout.buffer, "w", zipfile.ZIP_DEFLATED) as output:
                output.writestr("manifest.json", json.dumps({"objects": files}))
                for file in staging.rglob("*"):
                    if file.is_file():
                        output.write(file, file.relative_to(staging).as_posix())
        finally:
            if staging.is_relative_to(BACKUPS.resolve()):
                shutil.rmtree(staging)
    else:
        print(restore_backup(arguments.restore) if arguments.restore else create_backup(arguments.docker))


if __name__ == "__main__":
    main()
