# MolecuLens Nexus

A project-scoped research workspace for human-guided molecular design, adaptive model selection, virtual experiments, and experimental feedback. It uses Next.js, FastAPI, SQLAlchemy, and persistent scientific jobs.

The December 2026 build adds a light research workspace, dynamic public data discovery, a functional RDKit template lab, versioned dataset releases, local model training, and a contextual assistant. The live verification imported EGFR and 1M17, ran a real structure transformation, and trained two solubility baselines on published ESOL measurements in an isolated QA database. [Transformation and verification](docs/transformation.md)

## Run the existing Windows installation

Use PowerShell and start each terminal from the project folder. Terminal 1 provides the WebAssembly chemistry engine on machines where native RDKit cannot load.

```powershell
Set-Location frontend
npm run science:wasm
```

Terminal 2 starts the API and the embedded worker.

```powershell
Set-Location backend
$env:NEXUS_RDKIT_WASM_URL = 'http://127.0.0.1:8010'
$env:NEXUS_ENABLE_PUBLIC_DOWNLOADS = 'true'
& ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 3 serves the existing standalone frontend build.

```powershell
Set-Location frontend
npm run start
```

Open `http://127.0.0.1:3000/login`. The local administrator account is in `backend/runtime/bootstrap.json`. Keep the database, stored objects, and `backend/runtime/secrets.key` together. The API reference is at `http://127.0.0.1:3000/api/docs`.

## Install or rebuild

Use Python 3.12+ and Node 22+. For a new installation, create the project's virtual environment and install dependencies.

```powershell
Set-Location backend
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
Set-Location ../frontend
npm install --include=optional
$env:MOLECULENS_FULL_STACK = '1'
node scripts/verify-connected.mjs
npm run prepare:science
npm run build
```

Native RDKit takes priority when it loads. The loopback WebAssembly worker uses the installed `@rdkit/rdkit` package for structure validation, descriptors, fingerprints, and supported reaction templates. Native conformers, scaffold splits, and native atom mapping still use Python RDKit. Stop the standalone frontend before rebuilding on Windows.

## Verification and deployment

| Topic | Reference |
|---|---|
| Current feature status, real data, models, and setup | [Transformation](docs/transformation.md) |
| API and scientific adapter contracts | [API guide](docs/api-and-adapters.md) · [OpenAPI](docs/openapi.json) |
| PostgreSQL, Redis, MinIO, TLS and backups | [Deployment](docs/deployment.md) |
| Existing scientific workflows and interpretation | [User guide](docs/user-guide.md) · [Scientific limitations](docs/scientific-limitations.md) |
| Earlier offline profile and project history | [Pre-transformation handoff](docs/project-handoff.md) · [November verification](docs/verification.md) |
