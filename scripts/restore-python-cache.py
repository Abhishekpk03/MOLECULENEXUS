"""Restore compatible, already cached wheels into a workspace wheelhouse.

Reads the user's pip cache without modifying it. No network requests are made.
"""

from pathlib import Path
from zipfile import ZipFile, is_zipfile
import shutil
import sys

cache = Path(sys.argv[1])
destination = Path(sys.argv[2])
destination.mkdir(parents=True, exist_ok=True)
requested = {
    "fastapi", "starlette", "pydantic", "pydantic_core", "annotated_types",
    "annotated_doc", "typing_extensions", "typing_inspection", "anyio", "idna",
    "sniffio", "uvicorn", "click", "h11", "sqlalchemy", "greenlet",
    "pytest", "pytest_asyncio", "pluggy", "packaging", "iniconfig", "pygments",
    "colorama", "httpx", "httpcore", "certifi", "python_multipart",
    "pydantic_settings", "python_dotenv", "cryptography", "cffi", "pycparser",
    "bcrypt", "numpy", "psycopg", "psycopg_binary", "rdkit", "alembic",
    "redis", "boto3", "botocore", "s3transfer", "jmespath", "mako",
    "pillow", "websockets", "setuptools", "wheel", "six", "python_dateutil", "tzdata",
}
for response in cache.rglob("*.body"):
    if not is_zipfile(response):
        continue
    with ZipFile(response) as archive:
        metadata_path = next((name for name in archive.namelist() if name.endswith(".dist-info/METADATA")), None)
        if metadata_path is None:
            continue
        metadata = archive.read(metadata_path).decode("utf-8")
        fields = dict(line.split(": ", 1) for line in metadata.splitlines() if line.startswith(("Name: ", "Version: ")))
        normalized = fields["Name"].lower().replace("-", "_")
        if normalized not in requested:
            continue
        wheel_path = metadata_path.rsplit("/", 1)[0] + "/WHEEL"
        wheel = archive.read(wheel_path).decode("utf-8")
        tags = [line.removeprefix("Tag: ") for line in wheel.splitlines() if line.startswith("Tag: ")]
        tag = next((value for value in tags if value.startswith("py3-") and value.endswith("-any")), None)
        if tag is None:
            tag = next((value for value in tags if value.endswith("-win_amd64") and (value.startswith("cp314-") or "-abi3-" in value)), None)
        if tag is None:
            continue
        filename = f"{normalized}-{fields['Version']}-{tag}.whl"
        shutil.copyfile(response, destination / filename)
        print(filename)
