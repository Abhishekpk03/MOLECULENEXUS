# MolecuLens Nexus architecture

## Product boundary

The desktop web application follows a target → molecular profiling → routing → evaluation → portfolio → researcher approval → experiment → feedback workflow. Experimental measurements, deterministic chemical calculations, model predictions and unavailable services have distinct validation states. The release does not contain clinical validation, immersive hardware or laboratory actuation.

## Application structure

- `frontend` contains the Next.js App Router application, strict TypeScript contracts, scientific workspaces, adapted accessible UI primitives and browser scientific adapters.
- `backend/app` contains FastAPI endpoints, SQLAlchemy entities, organisation and project authorization, audit recording, object storage, chemical services and a durable asynchronous worker.
- `backend/alembic` owns schema migrations. PostgreSQL is the deployment database. SQLite is a local development and test adapter using the same ORM entities and constraints.
- `data` contains a source manifest for the public EGFR benchmark. Downloaded records are verified on ingestion. Values that have not been retrieved are null.
- `tests` and backend tests exercise contracts, permissions, data integrity, workflows, jobs, exports and browser interactions.
- Docker Compose deploys the frontend, API, PostgreSQL, Redis, MinIO and a separately supervised worker.

## API and persistence contracts

All application requests use `/api/v1`. Next.js proxies this path to FastAPI, keeping session cookies same-origin. Opaque, expiring, server-stored session tokens use HttpOnly cookies. Mutations require an origin check and CSRF header. Roles grant operations, with additional project membership checks and organisation filters on every resource read. The API provides paginated collections, detail records, typed mutations, persisted asynchronous jobs and structured error responses.

Scientific entities reference a provenance record with source URI, source identifier, retrieval time, author, project, molecule version, target version, model version, dataset version, workflow version and validation status. Uploads are content-addressed, size-limited, parsed and stored separately from application code. Report snapshots pin versions and input hashes.

Database relationships include organisation → users/roles/projects, project → members/targets/molecules/experiments/reports, target → proteins/pockets, molecule → versions/conformers/assays/predictions/results, model → versions/datasets, experiment → results/approvals, reaction → routes, and job → input/output/provenance. All tenant records carry an organisation identifier.

## Scientific services

Services share a capability contract containing status, engine/version, supported inputs, output schema, provenance requirements and limitations. RDKit handles parsing, descriptors, fingerprints, conformer generation and molecular file validation when installed. A service without a validated model returns a structured unavailable result and never generates a surrogate affinity, toxicity score, uncertainty, docking score or yield.

The router checks property support, molecule/target features, applicability evidence, versioned validation, calibrated uncertainty, disagreement and runtime/cost. It records each decision and documented override. Ranking operates only on supplied evidence and excludes missing hard-filter values. Information gain requires a calibrated uncertainty model. Feedback calculates errors for compatible observed/predicted units and creates a reviewable recalibration request rather than silently changing a deployed model.

## Jobs and recovery

A durable database queue is the asynchronous-worker equivalent. Workers claim jobs with leases, record heartbeats, support cancellation and retries, and recover expired leases. Results and state changes commit atomically. PostgreSQL workers use row locks. Development runs one worker. Redis backs distributed rate limits in deployment. Scientific engines execute behind adapters with bounded inputs and timeouts.

## Interface

The Bioluminescent Molecular Observatory uses the exact requested colour variables. Space Grotesk, Inter and IBM Plex Mono are configured with local font delivery when assets are available. Navigation groups project work, molecular intelligence, decisions and governance. All 20 requested routes have distinct workspaces and common API state handling, breadcrumbs and context actions. The molecule workspace uses a context bar, scientific rail, central real-coordinate viewer, evidence drawer and analysis strip.

3Dmol.js, RDKit WASM, SmilesDrawer, XYFlow and ECharts are isolated browser adapters. They report missing runtime assets explicitly. Offline development must continue to expose uploaded molecular files, provenance, tabular coordinates and backend capabilities even when a visualization library is unavailable.

## Implementation phases and dependencies

1. Foundation establishes schemas, sessions, RBAC, API contracts, projects, shell and tokens.
2. Scientific data adds source importers, targets, versioned molecules, validated uploads and real-coordinate viewing.
3. Intelligence adds the registry, router, service boundaries, asynchronous evaluation and reliability evidence.
4. Design adds constrained generation adapters, versioned molecular edits and review actions.
5. Chemistry adds persisted reactions, routes, conditions and engine status.
6. Decisions adds evidence-based rankings, Pareto portfolios, diversity and active-learning requests.
7. Experiments adds human approval, protocols, result ingestion, QC, comparison and feedback.
8. Governance adds reproducible reports, audit inspection, retention, deployment and all-route verification.

Each phase is verified against API behavior, persistence, authorization, scientific wording and UI states before proceeding. The implementation matrix and decision log record actual verification and missing services.
