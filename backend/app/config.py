from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="NEXUS_", extra="ignore")

    environment: str = "development"
    database_url: str = "sqlite:///./runtime/nexus.db"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"
    session_hours: int = 12
    storage_path: Path = Path("runtime/objects")
    storage_backend: str = "local"
    s3_endpoint: str = "http://minio:9000"
    s3_bucket: str = "moleculens"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    redis_url: str = ""
    secrets_key: str = ""
    bootstrap_email: str = "researcher@moleculens.local"
    bootstrap_password: str = ""
    seed_benchmark: bool = True
    embedded_worker: bool = True
    worker_poll_seconds: float = 1.0
    job_lease_seconds: int = 120
    job_max_attempts: int = 3
    max_upload_bytes: int = 15 * 1024 * 1024
    max_molecules_per_upload: int = 100
    enable_public_downloads: bool = False
    scientific_adapter_url: str = ""
    scientific_adapter_key: str = ""
    docking_engine_path: str = ""
    rdkit_wasm_url: str = ""
    assistant_provider: str = "local"
    assistant_base_url: str = ""
    assistant_model: str = ""
    assistant_api_key: str = ""
    retention_days: int = 365

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def validate_production(self) -> None:
        if self.production:
            if not self.database_url.startswith("postgresql"):
                raise RuntimeError("Production requires PostgreSQL.")
            if not self.secrets_key:
                raise RuntimeError("NEXUS_SECRETS_KEY is required in production.")
            from cryptography.fernet import Fernet
            try:
                Fernet(self.secrets_key.encode())
            except ValueError as error:
                raise RuntimeError("NEXUS_SECRETS_KEY must be a valid Fernet key.") from error
            if not self.redis_url:
                raise RuntimeError("NEXUS_REDIS_URL is required for distributed rate limits.")
            if any(not origin.startswith("https://") for origin in self.origins):
                raise RuntimeError("Production origins must use HTTPS.")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.production and not settings.secrets_key:
        from cryptography.fernet import Fernet
        import os
        key_path = Path("runtime/secrets.key")
        key_path.parent.mkdir(exist_ok=True)
        if not key_path.exists():
            try:
                descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as output:
                    output.write(Fernet.generate_key())
            except FileExistsError:
                pass
        settings.secrets_key = key_path.read_text().strip()
    return settings
