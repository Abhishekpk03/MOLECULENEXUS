# Feature implementation matrix

Status describes the integration in the **current verified local profile**, not the existence of a screen. A connected algorithm may still need scientific input before it can return a result. A model advertised as connected in the registry has passed a connection check; its live requests can subsequently fail.

| Feature | Status | Implementation and practical limit |
|---|---|---|
| Sessions, CSRF, passwords and sign-out | CONNECTED | Hashed opaque sessions, HttpOnly cookies, scrypt, origin checks, revocation and rate limits. Local HTTP cookies are development-only. |
| Seven roles, organisations and project membership | CONNECTED | Backend authorization and tenant filters; permission and isolation tests. Organisation provisioning has no public self-signup flow. |
| Project management and membership | CONNECTED | Persistent objectives, members, collections, timeline and linked records. |
| PostgreSQL deployment | BLOCKED | PostgreSQL-compatible schema and Alembic migration provided; infrastructure validation is pending because Docker/PostgreSQL are absent. |
| Local development persistence | SIMULATED FOR DEVELOPMENT | SQLite is a real durable development adapter using the same ORM and constraints. It does not emulate scientific measurements. |
| Distributed Redis rate limits | BLOCKED | Client/configuration implemented; Redis runtime unavailable locally. Production fails closed if configured Redis is unavailable. |
| Object storage | CONNECTED | Local content-addressed objects and permission-checked downloads. S3/MinIO deployment adapter awaits infrastructure verification. |
| Durable jobs | CONNECTED | Database queue, leases, exclusive claims, cancellation, retry and lost-worker recovery. SQLite uses one worker. |
| Target registry and protein upload | CONNECTED | Versioned target provenance and validated PDB coordinate records. Biological confidence remains separate. |
| EGFR/PDB 1M17 and 15-ligand manifest | CONNECTED | Public source entries with null unretrieved scientific fields. Names are not represented as verified molecular structures. |
| PubChem/PDB/ChEMBL importers | BLOCKED | Source-linked HTTP importers implemented; outbound retrieval disabled on this host. BindingDB is a source reference, not a connected importer. |
| SMILES/MOL/SDF processing | CONNECTED | Native input checks and V2000 coordinate parsing; full chemical identity and stereochemistry validation require RDKit. |
| RDKit descriptors, fingerprints and conformers | BLOCKED | Genuine Python RDKit interfaces, pinned seeds and versioned files; wheel unavailable locally. No substitute descriptor values. |
| Similarity, substructure and activity cliffs | BLOCKED | RDKit-based algorithms and source-compatible assay checks implemented; runtime chemistry checks pending. |
| Real 2D structure drawing | BLOCKED | RDKit SVG/WASM and SmilesDrawer integrations; renderer dependencies absent locally. SMILES and coordinates remain inspectable. |
| Protein/ligand/docking 3D workspace | BLOCKED | Genuine 3Dmol integration for representations, surfaces, selection, labels, measurements, PNG export and version comparison. WebGL runtime cannot be verified without 3Dmol assets. |
| Atom uncertainty/disagreement and contacts | AWAITING SCIENTIFIC VALIDATION | Coordinate hashes, range and geometry checks implemented. Requires genuine atom/contact outputs and browser graphics validation. |
| Persistent two/three-molecule comparison | CONNECTED | Each selected current version loads its own assays, complete prediction contract and optional coordinate viewer. |
| Model/dataset registry and human review | CONNECTED | Versioned training/validation/applicability evidence, review history, connection check and immutable routing overrides. Numeric model metrics remain absent without supplied evidence. |
| Adaptive model routing | CONNECTED | Profiles compatibility, target applicability, calibration, uncertainty, disagreement, runtime/cost and records explanations. Local biological requests select no eligible model. |
| Interactive XYFlow router | BLOCKED | Genuine connected-profile canvas; local profile presents the recorded decision graph and evidence. |
| Binding/activity/selectivity/off-target inference | AWAITING CREDENTIALS | Adapter endpoints and model provenance checks exist. No engine or scientifically validated model supplied. |
| ADMET/toxicity/solubility/permeability/stability | AWAITING CREDENTIALS | Independent endpoint service boundaries and unavailable outcomes; no safety score or measurement fabricated. |
| PK/PD/physiological response | AWAITING CREDENTIALS | Adapter interface; species, dosing, assay context and validated models are still required. |
| Docking execution and pose persistence | AWAITING CREDENTIALS | Prepared-target/model adapter and chemically validated pose persistence; no installed docking engine or prepared 1M17 structure. |
| Generation and constrained scaffold proposals | AWAITING CREDENTIALS | Versioned request/constraints, proposal ingestion and review actions. Biological objectives are not asserted as satisfied merely because a structure passes parsing. |
| Human molecular modification and version history | CONNECTED | New versions, independent profiles and provenance; previous identities and evidence remain pinned. |
| Reaction hypotheses and chemistry review | CONNECTED | Persistent real reactants/products/conditions, jobs and human review. Engine proposals preserve human hypotheses. |
| Reaction prediction, retrosynthesis and feasibility | AWAITING CREDENTIALS | Model adapters and evidence/route persistence. Yields, starting-material availability and route confidence remain unassessed without evidence. |
| Candidate nomination and human approval | CONNECTED | Version-pinned portfolio records, categories, rationale and approval history. Approval is not a scientific safety certification. |
| Pareto ranking and hard filters | CONNECTED | Genuine non-dominance algorithm; compatible units/targets, calibrated applicability, complete objectives and rejected-candidate exclusion. Missing evidence produces unranked candidates. |
| Diversity selection | BLOCKED | MaxMin Morgan fingerprint selection requires RDKit and qualified structures. |
| Active learning | CONNECTED | Conditional Gaussian information gain with declared measurement-noise variance, calibrated standard deviation, target scope and deduplication. No recommendations without qualifying evidence. |
| Experiment proposals, protocols and approval | CONNECTED | Explicit product-level reviewer confirmation; predicted version/target/property/unit can be pinned through the UI. No laboratory actuation. |
| Result upload, CSV ingestion, QC and feedback | CONNECTED | Atomic source-linked uploads, observed-minus-predicted errors for compatible evidence, development-fixture exclusion. |
| Automatic retraining or recalibration deployment | AWAITING SCIENTIFIC VALIDATION | Review requests are persisted; deployed models do not change automatically. Training/holdout adapters and approved release evidence are required. |
| HTML/JSON/CSV reports | CONNECTED | Immutable scientific snapshots, full prediction contracts, escaping, formula-safe CSV and export audit. PDF uses browser print; no native PDF engine. |
| Governance, audit, encrypted secrets and preferences | CONNECTED | Hash-chain verification, encrypted credentials, retention settings and persistent user preferences. Off-host audit anchoring remains future work. |
| Encrypted backup/isolated restore | CONNECTED | AES-GCM authentication, database/object hashes, safe extraction, corruption tests and local database restoration. Docker dump restoration is unverified. |
| Scheduled retention, institutional SSO and external KMS | FUTURE SCOPE | Retention policy is recorded; no automatic destructive deletion, identity-provider connection or key-rotation automation is claimed. |
| Voice command interpretation/confirmation | CONNECTED | Typed command palette uses the same interpreter and confirms important actions. Laboratory approval commands are unsupported. |
| Browser speech recognition | BLOCKED | Web Speech capability detection and UI exist. Recognition needs a compatible browser/service and has not been verified locally. |
| Dependency-complete frontend and fonts | BLOCKED | Full stack source and preparation scripts are provided; required packages cannot be downloaded on this host. |
| Docker production deployment | BLOCKED | Compose, health checks, migrations and non-root images exist; build/runtime verification requires Docker and networking. |
| AR/VR, advanced hand tracking, robotics, clinical validation | FUTURE SCOPE | Explicitly outside the implemented desktop release. |

All 20 routes have separate App Router entry points and context-specific actions. Their browser and accessibility evidence is recorded in [verification](verification.md). The public benchmark, dependency-complete scientific visualization and production infrastructure are still acceptance limitations, not completed scientific capabilities.
