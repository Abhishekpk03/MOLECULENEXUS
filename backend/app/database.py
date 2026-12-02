from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from .config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
if settings.database_url.startswith("sqlite"):
    Path("runtime").mkdir(exist_ok=True)

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False, "timeout": 30} if settings.database_url.startswith("sqlite") else {},
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def sqlite_configuration(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session


def initialize_database() -> None:
    from . import models  # noqa: F401
    if not settings.production:
        Base.metadata.create_all(engine)
        # Additive development upgrade preserves records created during the build.
        from sqlalchemy import inspect, text
        columns = {column["name"] for column in inspect(engine).get_columns("molecule_versions")}
        if "profile" not in columns and engine.dialect.name == "sqlite":
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE molecule_versions ADD COLUMN profile JSON NOT NULL DEFAULT '{}'"))
        conformer_columns = {column["name"] for column in inspect(engine).get_columns("conformers")}
        if "protein_id" not in conformer_columns and engine.dialect.name == "sqlite":
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE conformers ADD COLUMN protein_id VARCHAR(64) REFERENCES proteins(id)"))


def utc_iso(value) -> str | None:
    if value is None:
        return None
    from datetime import timezone
    return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()
