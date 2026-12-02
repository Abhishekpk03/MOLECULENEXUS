# API and scientific adapter contracts

Live OpenAPI: `/api/openapi.json`; interactive reference: `/api/docs`. `openapi.json` in this directory is an exported application contract. The Next.js server proxies `/api/*` to FastAPI so browser requests and cookies share one origin. Frontend read contracts are in `frontend/src/lib/types.ts`, client mutations use Zod where applicable, and backend mutations use strict Pydantic v2 schemas.

## Authentication and errors

`POST /api/v1/auth/login` accepts email/password and sets `nexus_session` and `nexus_csrf`. Only hashes are stored server-side. Mutations must send `X-Nexus-CSRF` with the CSRF cookie value and use an allowed origin. Expired/revoked sessions return 401; role/membership denials return 403; inaccessible tenant records return 404. Invalid scientific inputs return 422; version/uniqueness conflicts return 409; missing infrastructure can return 503. Errors include `detail` and optional field-specific `errors`.

Do not pass scientific-service API keys in browser JavaScript. Administrator secret endpoints encrypt organisation credentials and never return their plaintext. Scientific endpoint URLs come from trusted deployment configuration.

## Resource boundaries

| Resource family | Principal operations |
|---|---|
| `/projects`, `/projects/{id}` | Create/update projects; membership, detail/timeline and linked records. |
| `/targets`, `/targets/{id}`, `/proteins/{id}/structure` | Source-attributed targets, PDB uploads and real coordinate retrieval. |
| `/molecules`, `/molecules/upload`, `/molecules/{id}/versions` | Paginated registry, native/RDKit parsing, new chemical versions and file provenance. |
| `/molecules/{id}/structure`, `/molecules/{id}/graphics` | Version/conformer coordinates and coordinate-matched atom/contact evidence. |
| `/models`, `/datasets`, `/model-versions/{id}/review`, `/model-versions/{id}/connect` | Dataset/model versions, scientific review and pinned engine readiness. |
| `/router/decisions`, `/router/decisions/{id}/override` | Stored profiling/selection evidence and immutable, justified overrides. |
| `/jobs`, `/jobs/{id}/cancel`, `/jobs/{id}/retry` | Version-pinned asynchronous computations and durable lifecycle. |
| `/candidates`, `/candidates/{id}/approval` | Version-specific portfolio nomination and explicit human review. |
| `/reactions`, `/reactions/{id}/review` | Human hypotheses, chemistry conditions, routes and review. |
| `/experiments`, `/experiments/{id}/approval`, `/experiments/{id}/results` | Protocol proposal, confirmation, source-linked observations and result CSV uploads. |
| `/results/{id}/qc`, `/feedback/{id}/review` | Quality control, compatible errors and reviewed learning actions. |
| `/reports`, `/reports/{id}/snapshot`, `/reports/{id}/download` | Immutable HTML/JSON/CSV snapshots and audited exports. |
| `/governance`, `/governance/audit/verify`, `/settings/secrets`, `/auth/preferences` | Roles, audit integrity, policy, encrypted keys and persistent preferences. |

The OpenAPI export defines exact request fields; this table is a navigation guide. Object URLs under `/files/{object_key}` always enforce tenant/project access.

## Job lifecycle

```json
{
  "kind": "solubility",
  "project_id": "<authorized-project>",
  "molecule_id": "<registered-molecule>",
  "molecule_version": 1,
  "target_id": null,
  "parameters": {},
  "idempotency_key": "<unique-workflow-key>"
}
```

`POST /api/v1/jobs` returns 202 with the persisted job. States are queued, running, completed, failed, cancelled and retrying. Input pins molecule/target/workflow context and reaction/file hashes where applicable. A reused idempotency key must match the same inputs; a conflict returns 409. Worker claims use leases and recovery; cancellation is checked before committing results. The orchestration state and `output.status` are distinct: absence of a scientific engine returns a completed job with an unavailable scientific outcome and no surrogate value.

## External model interface

Configure `NEXUS_SCIENTIFIC_ADAPTER_URL`. The service must implement authenticated `GET /v1/health`:

```json
{"models":[{"service":"solubility","version":"<pinned-version>","status":"ready"}]}
```

Every service accepts `POST /v1/{service}` with:

```json
{
  "input": {
    "smiles": "<validated-isomeric-SMILES>",
    "molecule_id": "<id>",
    "molecule_version": 1,
    "target_id": null,
    "target_version": null,
    "parameters": {}
  },
  "model": {
    "id": "<model-version-id>",
    "version": "<pinned-version>",
    "dataset_id": "<dataset-id>",
    "dataset_version": "<pinned-release>",
    "dataset_source": "<source-reference>",
    "properties": ["logS"]
  }
}
```

Response schema is `ServiceOutput` in `backend/app/science/contracts.py` and `scientific-service.schema.json`. It contains `status` (completed/failed/unavailable), matching service, message, predictions, data and limitations. Every numeric prediction requires the complete `ScientificPrediction` schema, finite values, timezone-aware timestamp, pinned model/dataset versions, supported property and `computational_prediction` validation status. Unknown reliability must remain null/unassessed. Invalid contracts fail without substituted results. The current HTTP adapter timeout is 45 seconds; engines requiring longer runs should manage their computation behind the service boundary with bounded requests.

Service names: descriptors, fingerprints, conformers, activity, binding, selectivity, admet, toxicity, solubility, permeability, stability, pkpd, docking, synthesis, reaction, retrosynthesis, uncertainty, calibration, ood, activity_cliffs, ranking, active_learning and generation. Local descriptors/fingerprints/conformers use genuine RDKit; ranking/active learning use documented evidence algorithms. Other services require actual model/engine adapters.

## Geometry, proposals and routes

Generation `data.generated_molecules` supplies named SMILES proposals; ingestion validates chemical parsing and scaffold constraints. Property objectives require separate evaluation and are not marked satisfied on registration.

Docking `data.docking_pose` supplies SDF pose content and a matching prepared protein identifier. Atom overlays use `kind`, atom-indexed values, unit, method and the displayed coordinate SHA-256. Contacts use geometry, annotation kind and coordinate hash. `backend/app/science/graphics.py` validates mapping and geometry before persistence. No contact or uncertainty overlay is inferred merely to decorate the viewer.

Reaction output may supply proposed products and `data.routes` containing steps, starting-material source records, engine confidence and costs. Products are checked with RDKit and retained as computational proposals while human-entered hypotheses remain intact. Numeric endpoint claims must use the complete prediction contract. Bare route scores are not assumed calibrated confidence or observed yields.

## Scientific decision inputs

Ranking parameters contain named objective directions, `objective_units` and optional finite `hard_filters`; the job carries the target context. Compatible calibrated in-domain predictions or genuine descriptor calculations provide objective values. Rejected candidates and missing objective/filter evidence are excluded. Output pins supporting prediction/version references and resets stale ranks.

Active-learning parameters require property, exact measurement unit and positive assay-supported measurement-noise variance. Only compatible current-version calibrated Gaussian standard-deviation predictions qualify. Results are conditional information gain in nats; they are not guaranteed experimental benefit.

Observation CSV headers are `value,unit,replicate,notes`. Uploads require source identifier and evidence kind: experimental, computational_validation or development_fixture. Rows are validated atomically and units must match the approved experiment. QC precedes error comparison; fixture observations never feed scientific recalibration.
