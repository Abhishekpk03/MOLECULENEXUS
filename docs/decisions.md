# Engineering decisions

## D001 — Offline development and production infrastructure

Original requirement requests PostgreSQL, Redis, Docker and real public data. The environment denies outbound network access and has no Docker binary. Use a SQLite development adapter with the same SQLAlchemy schema and a durable database worker, and ship PostgreSQL, Redis and MinIO deployment configuration. Benefit is a locally testable persistent application. Production concurrency and storage are verified separately when infrastructure is available. Alternatives considered were an in-memory demo and halting implementation. Final decision is to keep persistence and honest integration states.

## D002 — Scientific values and source verification

Original requirement requests 12–15 verified public EGFR ligands with activity and ADMET. Seed the 15-compound public-source manifest and verified imported records when source retrieval succeeds. Unretrieved identifiers, structures and measurements stay null and carry an awaiting-source state. Never reconstruct a pharmaceutical structure from an unverified recollection. Benefit is reproducible provenance without invented measurements. The network restriction leaves the initial public-data import pending. Users can import source files through the same validated pipeline.

## D003 — Asynchronous worker

Original requirement allows Celery or an equivalent asynchronous worker. Use a separately supervised SQLAlchemy-backed queue with leases, retry limits, cancellation and idempotent result commits. This reduces the number of local dependencies while preserving durable job state. PostgreSQL row locks and a single-worker SQLite adapter have different concurrency profiles. Celery remains an optional future deployment adapter.

## D004 — Unavailable browser dependencies

The exact stack includes scientific and interaction packages absent from the local cache. Ship genuine package integrations and an asset preparation step. The offline profile compiles the cached application libraries and displays an unavailable state where a required scientific runtime is missing. The UI retains data inspection and provenance. Alternatives were fabricated renderers and network-only pages. Final decision is genuine adapters with explicit capability checks.

## D005 — Project and asynchronous response consistency

Original requirement is an integrated project-scoped workflow. Browser use exposed a project-selection race and stale query responses after mutations/session changes. Validate project selection only against fresh project results; use query/session generations to discard stale responses and stable workspace callbacks. Benefit is reliable creation and selection across routes. Alternative was forcing full reloads. Final decision preserves reactive workflows and records browser regression checks.

## D006 — Molecular versions and chemical identity

Original requirement includes version history and scientific traceability. Historical views use their own profile, coordinates, predictions and provenance. Structural modification clears previous PubChem identity associations instead of assigning the original drug identity to an edited molecule. Candidate comparisons use the pinned version. Benefit is preventing silent evidence transfer across different structures. Alternative was treating all versions as one identity. Final decision requires explicit version compatibility.

## D007 — Immutable router overrides

Original requirement allows a human model override and routing history. Create a new documented decision referencing the original rather than mutating its evidence. Benefit is reproducible review and rollback. Alternative was replacing the selected model on the original record. Final decision retains both decisions and their audit history.

## D008 — Compatible portfolio and feedback evidence

Original requirement requests multi-property ranking and prediction-versus-experiment plots. Require exact property units and a selected target for target-dependent objectives; exclude uncalibrated/OOD/fixture predictions and human-rejected candidates. Clear old ranks whenever evidence changes. Feedback plots separate endpoint/unit/target groups. Benefit is avoiding visually persuasive comparisons of incompatible scientific quantities. Alternative was pooling every numeric property. Final decision is conservative evidence-based eligibility with pinned supporting records.

## D009 — Explicit active-learning assumptions

Original requirement is information-gain experiment selection. Implement conditional Gaussian entropy reduction only for calibrated predictive standard deviation and declared positive assay noise variance in matching squared units. Scope to one target, current molecular versions and one recommendation per molecular observation. Benefit is an explainable, testable method. Alternative was assigning an invented information-gain score to every candidate. General Bayesian experiment design remains an adapter extension.

## D010 — Coordinate-matched graphical evidence

Original requirement includes docking poses, contacts and uncertainty/disagreement overlays. Persist protein-associated conformers and chemically checked poses; require coordinate SHA-256 for atom/contact annotations and validate atom ranges and geometric consistency. Benefit is preventing overlays from a different pose being shown as evidence. Alternatives were decorative contacts or unindexed colour gradients. Final decision requires genuine annotation outputs; full WebGL testing remains dependency-blocked.

## D011 — Authenticated backup restoration

Original requirement includes backups and rollback. Use streaming AES-GCM, verify the tag before publishing plaintext, hash database/objects, read object references from the SQLite snapshot, reject unsafe/duplicate paths and restore into an isolated folder. Tests exposed Windows SQLite handle retention; connections now close explicitly. Benefit is reproducible recovery without overwriting live data. Alternative was an unencrypted ZIP or direct live restore. PostgreSQL cross-store capture requires quiesced writes and deployment testing.

## D012 — Exact tokens and accessible contrast

Original requirement fixes colour tokens and calls for clear contrast. Retain every exact token, apply a subtle dark overlay behind white ultraviolet action text, repair heading order/landmark names and description-list semantics. Benefit is the original visual identity with improved accessibility. Alternatives were changing the tokens or keeping failing contrast. Final decision uses axe checks and visual inspection; automated checks do not replace assistive-technology review.

## D013 — Prediction-linked experiments

Original requirement is a complete target-to-feedback workflow. Experiment proposals can select pinned prediction evidence and prefill target/property/unit. The API derives the predicted historical molecular version when no candidate version is specified and rejects incompatible inputs. Benefit is usable comparison after later molecular edits. Alternative was requiring API-only prediction linking. Final decision connects the interface to immutable scientific inputs and preserves independent experiments.

## D014 — Engine products preserve human hypotheses

Original requirement combines virtual reaction prediction and human review. Store engine-proposed products in computational evidence while retaining the researcher's original product hypothesis. Display full endpoint provenance and route source records rather than hardcoded unavailable labels when genuine outputs arrive. Benefit is before/after scientific traceability. Alternative was overwriting the human hypothesis with an engine result. Final decision separates the records within the same reaction workspace.

## D015 — Deterministic local model versions

Original requirement is model/dataset versioning and truthful integration state. On startup detect newly installed RDKit versions and register deterministic local engines as computational calculations, superseding older local versions. Benefit is accurate engine provenance after dependency installation. Alternative was freezing the offline startup status forever. Biological models still require independent scientific release review.

## D016 — Production verification boundary

Original requirement specifies a deployable production-oriented system and comprehensive verification. Ship non-root images, PostgreSQL/Redis/MinIO configuration, migration and adapter contracts, but record missing dependency/runtime/source checks instead of declaring production or scientific completion. Benefit is a concrete application and reviewable deployment path without false evidence. Alternatives were omitting the infrastructure or treating configuration as runtime verification. Final decision exposes every remaining blocker in the matrix and completion report.

## D017 — Complete registry and release workflow

Original requirement is a usable Model Observatory with versioned evidence. Final review found registration exposed only through the API. Add project-scoped model-family creation, dataset/version registration, release review and engine connection controls to the interface. Prevent an unvalidated model inheriting a peer model's connected label. Reset human confirmation when a review is reopened or its resource changes. Benefit is a complete institutional onboarding workflow without automatic scientific approval. Alternative was API-only administration. Final decision keeps genuine evidence requirements and tests both permitted and denied registration.
