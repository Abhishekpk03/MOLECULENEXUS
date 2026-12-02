"""Export the current PostgreSQL schema. Alembic revisions are maintained separately."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable
from app.database import Base
from app import models


tables = list(Base.metadata.sorted_tables)
statements = [str(CreateTable(table).compile(dialect=postgresql.dialect())).strip() for table in tables]
statements += [str(CreateIndex(index).compile(dialect=postgresql.dialect())) for table in tables for index in sorted(table.indexes, key=lambda index: index.name)]
sql = "-- MolecuLens Nexus PostgreSQL schema at Alembic head\n\n" + ";\n\n".join(statements) + ";\n"
(ROOT / "backend/schema.sql").write_text(sql, encoding="utf-8")
print(f"Exported {len(tables)} tables and {len(statements) - len(tables)} indexes.")
