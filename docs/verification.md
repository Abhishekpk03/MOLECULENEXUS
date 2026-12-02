# Executed verification

Verified on the restricted Windows workspace on 2026-11-22. The application uses Next.js 16.4.6, React 19.3.0, Node 26.13.1 and an isolated Python 3.14.6 environment. This is the **offline development profile**, with SQLite/local object storage and native browser adapters. Docker, public-network retrieval, RDKit and several scientific/browser packages are unavailable locally.

## Results

| Check | Actual result |
|---|---|
| Backend unit/API/integrity/permission/job/export tests | **62 passed, 1 skipped** |
| Skipped calculation | RDKit molecular-descriptor calculation; wheel unavailable locally |
| Frontend component/contract/route tests | **31 passed** |
| Strict TypeScript | Passed |
| Frontend lint | Passed, zero lint warnings |
| Next.js standalone production build | Passed; all 20 requested routes present |
| Browser route inspection | **20/20**, including login and parameterized detail pages |
| Mobile inspection at 390 × 844 | **20/20**, no horizontal document overflow |
| Axe WCAG 2 A/AA, WCAG 2.1 AA and best-practice audits | **Zero detected violations** across desktop and mobile route checks |
| Unhandled browser runtime exceptions | **Zero** |
| Unexpected HTTP server errors | **Zero** |
| Visual comparison | **20/20 passed** against newly captured local baselines |
| Frozen PostgreSQL schema | 35 ORM tables and 119 indexes exported; actual PostgreSQL migration/runtime is pending |
| Encrypted backup restoration | Authentication, corruption, path/size/duplicate rejection, database and object integrity tests passed |

There is a Starlette/httpx TestClient deprecation warning in the backend test environment. It does not invalidate the executed assertions. The production build emitted Windows webpack cache-snapshot warnings but completed successfully.

Visual baselines were created during this build and are not externally approved design baselines. Comparisons use a 2% changed-pixel threshold with a per-channel difference threshold of 20. They detect local layout changes; they do not establish scientific correctness or full dependency/font-profile visual validation. Automated axe checks do not prove complete accessibility compliance or replace assistive-technology review.

## Browser workflows exercised

An isolated QA account/database was used. No synthetic workflow records were added to the original research workspace.

After testing, the application was returned to its original database and generated credentials. A browser login, molecule-detail read and audit verification passed. The clean workspace retains one project, fifteen source-manifest records and zero QA candidates, experiments or jobs; the additive conformer/protein schema upgrade preserved those records. The API and standalone frontend remain running locally.

- Project creation, active-project persistence and target registration.
- SMILES registration and declared MOL coordinate fixture upload; native coordinate inspection and keyboard drawer resizing.
- Registry no-results/search recovery and two-molecule evidence comparison.
- Model-family, dataset-release and model-version registration in a newly created project; rejection of a release without scientific evidence.
- Target-specific model routing with persisted explanation and honest no-eligible-model state.
- Candidate nomination and explicit researcher review confirmation.
- Candidate-linked, target-linked experiment proposal and protocol approval.
- Source-linked declared observation upload, QC acceptance and fixture exclusion from scientific feedback.
- Immutable report snapshot and export; full prediction contract and job input/lifecycle pinning also exercised by API tests.
- Typed voice interpretation, confirmation before computation and prevention of laboratory approval commands.
- Durable solubility job with an unavailable scientific result, no substitute prediction and valid audit chain.
- Deliberately blocked API requests, visible error state and successful retry recovery.

Scientific unit checks include native molecular-file connectivity/integrity, geometric distance/angle calculations, Pareto dominance, observation errors and conditional information gain using declared fixtures. Actual drug property predictions, real protein/ligand rendering and RDKit descriptor/fingerprint/conformer computations have **not** been asserted as verified.

## Artifacts

`runtime/browser-tests/workflow-verification.json` records the final workflow, accessibility and responsive checks. `runtime/browser-tests/visual-verification.json` records the final visual comparisons. Route/workflow/mobile PNGs, baselines and the route contact sheet are retained there. `verification-results.json` in this directory is a portable summary with machine-readable browser evidence; it contains no credential values.

`openapi.json` and `scientific-service.schema.json` are exported contracts. `backend/schema.sql` and Alembic revision 0001 reflect the current ORM. The GitHub quality workflow and read-only PostgreSQL schema verifier are provided but have not been executed by a connected CI runner in this environment.

## Repeat locally

From the repository root, create a new QA database name so route/visual baselines start from a clean seed:

```powershell
& ./scripts/start-qa-api.ps1 -DatabaseName qa-check.db
```

Start the built frontend in another terminal. Then run:

```powershell
& ./backend/.venv/Scripts/python.exe scripts/browser-qa.py --credentials runtime/browser-tests/credentials.json --workflows
```

Use `--update-baselines` only when intentionally establishing a new baseline. Changes now fail the script when the visual threshold is exceeded. QA credentials must match the QA API, and Chrome must be installed or set through `NEXUS_TEST_BROWSER`. The driver creates an isolated headless profile, requires websockets/Pillow/axe-core, and uses `--no-sandbox` for this restricted Windows host. Its browser profile is a test-only environment.

Run backend checks with `backend/.venv/Scripts/python.exe -m pytest` from `backend`; frontend checks with `npm test`, `npm run typecheck`, `npm run lint` and `npm run build` from `frontend`. Stop the standalone frontend before rebuilding on Windows.

## Acceptance limitations

Full browser package/font integration, actual 3Dmol/WebGL interactions, RDKit calculations, verified 1M17/public ligand retrieval, populated source assays, scientific models, real speech recognition and Docker/PostgreSQL/Redis/MinIO/TLS/multi-worker deployment remain unverified or unavailable. Those integration statuses are documented in [the matrix](implementation-matrix.md). The build is a working persistent local application and reviewable deployment implementation; it is not certified production software, a fully populated pharmaceutical benchmark or a scientifically validated drug-design engine.
