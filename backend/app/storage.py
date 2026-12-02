import hashlib
import importlib.util
import mimetypes
import os
import re
import tempfile
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy.orm import Session
from .config import get_settings
from .models import StoredObject, User


class ObjectStorage:
    def __init__(self):
        self.settings = get_settings()
        self.root = self.settings.storage_path.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _client(self):
        if importlib.util.find_spec("boto3") is None:
            raise HTTPException(503, "The S3 storage SDK is unavailable. Install backend dependencies.")
        import boto3
        return boto3.client("s3", endpoint_url=self.settings.s3_endpoint,
                            aws_access_key_id=self.settings.s3_access_key,
                            aws_secret_access_key=self.settings.s3_secret_key)

    def put(self, db: Session, user: User, content: bytes, filename: str, project_id: str | None, media_type: str | None = None) -> StoredObject:
        if len(content) > self.settings.max_upload_bytes:
            raise HTTPException(413, "The file exceeds the configured upload limit.")
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename.replace("\\", "/")).name)[:180] or "file"
        checksum = hashlib.sha256(content).hexdigest()
        extension = Path(safe_name).suffix.lower()[:10]
        # Include project scope so identical content does not widen access.
        scope = hashlib.sha256((project_id or "organisation").encode()).hexdigest()[:16]
        key = f"{user.organisation_id}/{scope}/{checksum}{extension}"
        existing = db.query(StoredObject).filter_by(key=key, organisation_id=user.organisation_id).first()
        if existing is not None:
            return existing
        content_type = media_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
        if self.settings.storage_backend == "s3":
            self._client().put_object(Bucket=self.settings.s3_bucket, Key=key, Body=content, ContentType=content_type, ServerSideEncryption="AES256")
        else:
            destination = (self.root / key).resolve()
            if not destination.is_relative_to(self.root):
                raise HTTPException(400, "Invalid storage key.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
                temporary.write(content)
                temporary_name = temporary.name
            os.replace(temporary_name, destination)
        record = StoredObject(organisation_id=user.organisation_id, project_id=project_id, key=key,
                              filename=safe_name, media_type=content_type, size=len(content), sha256=checksum, uploaded_by=user.id)
        db.add(record)
        db.flush()
        return record

    def read(self, key: str) -> bytes:
        if self.settings.storage_backend == "s3":
            return self._client().get_object(Bucket=self.settings.s3_bucket, Key=key)["Body"].read()
        location = (self.root / key).resolve()
        if not location.is_relative_to(self.root) or not location.is_file():
            raise HTTPException(404, "Stored file not found.")
        return location.read_bytes()


storage = ObjectStorage()
