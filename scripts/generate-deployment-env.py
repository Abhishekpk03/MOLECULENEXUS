"""Generate deployment secrets in .env without printing their values."""
from pathlib import Path
import base64
import secrets
from cryptography.fernet import Fernet

root = Path(__file__).resolve().parents[1]
path = root / ".env"
if path.exists():
    raise SystemExit("An environment file already exists. Edit it to preserve the deployed credentials.")
source = (root / ".env.example").read_text()
replacements = {
    "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
    "REDIS_PASSWORD": secrets.token_urlsafe(32),
    "MINIO_ROOT_PASSWORD": secrets.token_urlsafe(32),
    "OBJECT_STORAGE_MASTER_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
    "NEXUS_SECRETS_KEY": Fernet.generate_key().decode(),
    "NEXUS_BOOTSTRAP_PASSWORD": secrets.token_urlsafe(24),
}
for name, value in replacements.items():
    source = source.replace(name + "=\n", name + "=" + value + "\n")
path.write_text(source)
print("Deployment secrets written to .env. Set the HTTPS origin and administrator email before deployment.")
