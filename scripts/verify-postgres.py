"""Verify a migrated PostgreSQL schema without changing its records."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from sqlalchemy import inspect
from app.database import Base, engine
from app import models  # noqa: F401

if engine.dialect.name != "postgresql":
    raise SystemExit("This check requires a separately configured PostgreSQL database.")
inspector = inspect(engine)
tables = set(inspector.get_table_names())
for name, table in Base.metadata.tables.items():
    if name not in tables:
        raise SystemExit(f"Missing migrated table: {name}")
    actual_columns = {column["name"] for column in inspector.get_columns(name)}
    expected_columns = {column.name for column in table.columns}
    if expected_columns != actual_columns:
        raise SystemExit(f"Column mismatch: {name}")
    actual_indexes = {index["name"] for index in inspector.get_indexes(name)}
    if not {index.name for index in table.indexes}.issubset(actual_indexes):
        raise SystemExit(f"Missing indexes: {name}")
    actual_keys = {(tuple(key["constrained_columns"]), key["referred_table"], tuple(key["referred_columns"])) for key in inspector.get_foreign_keys(name)}
    for constraint in table.foreign_key_constraints:
        expected = (tuple(constraint.column_keys), constraint.referred_table.name, tuple(element.column.name for element in constraint.elements))
        if expected not in actual_keys:
            raise SystemExit(f"Missing foreign key: {name}")
print(f"Verified {len(Base.metadata.tables)} PostgreSQL tables, columns, indexes and foreign keys.")
