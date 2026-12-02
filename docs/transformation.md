# MolecuLens Nexus transformation

## Implementation map

| Area | Implementation |
|---|---|
| Research workspace | A light overview with a task sequence, active target and versioned molecule, job results, and service status. Project context persists per user, including an optional pocket. A revision check prevents stale updates. Context history supports restoring an earlier selection, and structure edits retain the selected parent version in provenance. |
| Scientific discovery | Public lookup for PubChem and ChEMBL compounds, UniProt proteins, and RCSB PDB entries. Import by exact source identity with duplicate handling and source hashes. Attach public PDB or AlphaFold coordinates to a target or upload PDB, mmCIF, and single-record FASTA. |
| Dataset management | Import raw observation CSV, validate and standardize rows, export raw and cleaned records, inspect evidence types, missing data and duplicates, and create immutable derived releases. Use scaffold, chronological, or identity-disjoint holdouts. Merge same-target releases or append QC-accepted observations with their observation dates. |
| Virtual chemistry | Execute four curated RDKit reaction templates, sanitize and deduplicate products, compare descriptors and structures, inspect native atom mapping when available, and save a selected product as a molecular record with experiment lineage. |
| Target geometry | Parse the first coordinate model, expose chains, residues, reported missing residues, and bound components, and calculate ligand-to-residue distances. Store the pocket center, residue distances, coordinate hash and method. Docking jobs can pin this geometry and receptor input for the configured adapter. |
| Evaluation and decisions | Queue checks for the same molecular version and target from a visual evaluation workspace. Single-service jobs allow endpoint selection. The portfolio supports multiple named objectives with exact units and directions, Pareto layers, hard filters, and structural diversity. |
| Model training and routing | Train descriptor ridge regression and Morgan fingerprint k-nearest-neighbor regression on a versioned observation release. Record holdout metrics, conformal interval information, exact engine version, applicability, input requirements and artifacts. Compare validation errors within matched cohorts and record fallback attempts and the executed model version. |
| Research assistant | Save context-aware conversations with the selected project, molecule, target, pocket and relevant evidence. The local rules planner and optional hosted tool-call providers return structured plans. Explicit confirmation queues the permitted scientific jobs with their pinned inputs. |
| Experiments and learning | Preserve protocols, approvals, result ingestion, QC, and prediction-versus-observation comparisons. A one-compartment IV bolus and Emax module saves reproducible simulations. Acquisition strategies include Gaussian information gain, uncertainty sampling, query by committee, Morgan MaxMin diversity, expected improvement and Pareto-front uncertainty. |
| Persistence and contracts | The SQLite development adapter and PostgreSQL schema share ORM entities. Alembic revision `0002` adds sequences, dataset artifacts, research contexts, threads and turns. Current exports contain 40 tables, 137 indexes, and 92 operations across 75 API paths. Reports include the new dataset and target evidence. |

The prior research database remains the normal local workspace. Verification uses isolated SQLite databases under `runtime/transformation-qa`. [Database migration](../backend/alembic/versions/0002_research_workspaces.py) · [OpenAPI](openapi.json) · [Local setup](../README.md)

## Scientific operations and data sources

- **PubChem** resolves names and synonyms, CIDs, SMILES, InChI and InChIKey. **ChEMBL** supports compound identifiers and name lookup fallback. Existing ChEMBL assay ingestion retains the source endpoint and assay provenance. The live lookup exercised PubChem CID `702` and ChEMBL `CHEMBL25`. [Discovery adapter](../backend/app/science/discovery.py) · [ChEMBL assays](../backend/app/science/chembl.py)
- **UniProt** supplies protein/gene lookup, accession metadata, sequence and linked PDB IDs. **RCSB PDB** supplies entry metadata and PDB/mmCIF coordinates. **AlphaFold DB** is an optional predicted-coordinate source for the selected UniProt accession. The live verification imported `P00533` and its 1,210-residue sequence, fetched `1M17` in mmCIF format, parsed 2,560 atoms, and calculated a 20-residue geometric pocket around the resolved ligand. AlphaFold retrieval has adapter coverage and still needs live verification. [Protein import API](../backend/app/api/discovery.py) · [Coordinate processing](../backend/app/science/structures.py)
- **RDKit** computes deterministic identities, descriptors, graph fingerprints, similarity, substructure searches, and chemical files. The loopback RDKit WASM worker is a working alternative on this Windows machine. It computed nine descriptors for a saved virtual hydrolysis product. Products and PK/PD curves carry simulation or derivation labels. A template outcome does not establish reaction conditions, yield, or feasibility. The PK/PD simulation uses researcher-supplied parameters and records its assumptions. [RDKit integration](../backend/app/science/chemistry.py) · [WASM service](../frontend/scripts/chemistry-wasm.mjs) · [Virtual computation](../backend/app/science/virtual.py)
- **Published versus observed evidence.** Dataset imports carry declared source/evidence classes, and app-derived releases can link real submitted results after QC. Simulation and model-prediction rows stay out of model training. Active learning uses compatible current molecular versions, units and targets. Expected improvement requires an accepted experimental reference and Gaussian uncertainty. Passing QC supports workflow eligibility and retains the source class. [Dataset ingestion](../backend/app/api/datasets.py) · [Acquisition strategies](../backend/app/science/acquisition.py)

## Models verified in the live run

The verification run imported **1,128 published Delaney ESOL solubility records**. Its identity-disjoint partitions contained 675 train, 148 validation, 170 calibration and 135 test observations. Hyperparameters were fixed, validation RMSE ordered matching candidate models, and the test partition measured their held-out performance. Identity-held-out metrics describe this run and may benefit from scaffold similarity. The model artifacts and source hashes remain in the isolated scientific QA database. [Delaney ESOL study](https://doi.org/10.1021/ci034243x) · [Scientific verification runner](../scripts/verify-scientific-runtime.py) · [Verification evidence](../runtime/transformation-qa/science-verification.json)

| Actual trained model | Validation RMSE | Test RMSE | Test MAE | Test R² |
|---|---:|---:|---:|---:|
| Descriptor ridge regression | 0.9432 | 0.9955 | 0.7928 | 0.7800 |
| Morgan fingerprint k-nearest neighbors | 1.3197 | 1.3457 | 1.0202 | 0.5980 |

Errors are in log10 mol/L. Ridge was selected and executed for the version-pinned solubility request. These models are local regression baselines with internal validation and split-conformal intervals. Scientific release evidence and independent validation remain necessary before adopting a model for research decisions. The main local workspace can train the same methods using a release imported under **Datasets**. The UI records comparable errors, applicability and the origin of each model. [Training and inference](../backend/app/science/baselines.py) · [Router](../backend/app/science/router.py)

External and pretrained model releases can be registered with a service, dataset, version and evidence. Running them requires a deployment with the documented prediction contract. This build ships CPU-based local regression and deterministic chemistry. Neural models, classifiers, consensus docking, other trained endpoint models and model weights are supplied through configured adapters and their validated releases. [Model API and adapters](api-and-adapters.md)

## Start and configure

Follow the three-terminal Windows instructions in the README. The API must run from `backend` so relative runtime paths resolve consistently. `NEXUS_RDKIT_WASM_URL=http://127.0.0.1:8010` connects the optional development worker. `NEXUS_ENABLE_PUBLIC_DOWNLOADS=true` allows public requests; source terms, availability and attribution vary. `MOLECULENS_FULL_STACK=1` selects the connected browser profile at build time. [Windows setup](../README.md)

### Assistant provider

The default `NEXUS_ASSISTANT_PROVIDER=local` uses the in-app rules planner with the same persisted context and confirmation workflow. To use an external model, set the following backend-only variables in `backend/.env` for local development or the deployment secret store. The configured provider receives the request and a bounded summary of the current research context. [Assistant service](../backend/app/science/assistant.py)

| Environment variable | Configuration |
|---|---|
| `NEXUS_ASSISTANT_PROVIDER` | `openai_compatible` for Chat Completions tool calling or `anthropic` for Messages tool use. |
| `NEXUS_ASSISTANT_MODEL` | An API model ID available to the account with function calling or tool-use support. |
| `NEXUS_ASSISTANT_API_KEY` | Backend-only API key from the selected provider. |
| `NEXUS_ASSISTANT_BASE_URL` | Optional API base with the version path. Defaults to `https://api.openai.com/v1` or `https://api.anthropic.com/v1` for the selected provider. |

### Scientific inference and deployment

Configure `NEXUS_SCIENTIFIC_ADAPTER_URL` and `NEXUS_SCIENTIFIC_ADAPTER_KEY` for a trusted service. Register the exact model and dataset versions, attach the required validation and applicability evidence, obtain a review decision, then run the registry’s engine connection check. External outputs need the service, units, version, timestamps, and provenance required by the application contract. [Scientific adapter setup](api-and-adapters.md)

Compose uses native RDKit in the backend image, a separate worker, PostgreSQL, Redis, MinIO, and the connected Next.js build. Apply Alembic through the migration service and set HTTPS origins, Redis credentials, object-storage credentials, the Fernet key and the bootstrap administrator in deployment secrets. The SQL export was regenerated and offline PostgreSQL migration generation passed. Live PostgreSQL, multi-worker locking, Redis, storage, TLS and Docker still require staging verification. [Environment template](../.env.example) · [Deployment guide](deployment.md) · [Compose](../compose.yaml)

## Reproduce verification

The December 2 run recorded **71 backend tests passed, 2 native-RDKit tests skipped, and 34 frontend tests passed**. ESLint, both TypeScript profiles, connected asset preparation, the standalone build, and offline PostgreSQL DDL generation passed. The backend suite emits a Starlette/httpx TestClient deprecation warning. Headless Chrome loaded all **23 pages at 1440 × 1000 and 390 × 844** with zero detected axe WCAG 2 A/AA or 2.1 AA violations, horizontal overflow, or unhandled browser exceptions in the tested states. The browser also exercised the PK/PD chart, explicit assistant confirmation, and real template product creation. [Browser evidence](../runtime/transformation-qa/browser/verification.json) · [Scientific verification evidence](../runtime/transformation-qa/science-verification.json)

Run the backend checks from `backend`.

```powershell
& ./.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q
```

Run frontend checks from `frontend`. Node 26 can run tests in-process in an execution session that restricts child processes. The ordinary command is `npm test`.

```powershell
node --test --test-isolation=none tests/*.test.mjs
npm run lint
npm run typecheck
npx tsc --noEmit --project tsconfig.connected.json
```

To repeat the live source checks and train the two local solubility baselines, start the WASM worker from the README and run this command from `backend`. It needs connectivity to the public sources and writes its model artifacts to a new isolated QA workspace. [Live runner](../scripts/verify-scientific-runtime.py)

```powershell
& ./.venv/Scripts/python.exe -B ../scripts/verify-scientific-runtime.py
```

Headless browser verification takes a QA frontend URL and QA credentials file. Use a separate database, object-storage directory and test account for it. It checks the 23 application pages at desktop and mobile sizes plus interactive simulation, assistant and chemistry workflows. [Browser verifier](../scripts/verify-research-workspace.py) · [Browser results](../runtime/transformation-qa/browser/verification.json)

The QA frontend defaults to port 3100. Point the API's allowed origins at the QA frontend and supply the credentials for its isolated database. Run the verifier from the project root.

```powershell
& ./backend/.venv/Scripts/python.exe -B scripts/verify-research-workspace.py --base-url http://127.0.0.1:3100 --credentials runtime/browser-tests/credentials.json
```

## Remaining limits

- **Native-dependent chemistry.** Windows Application Control still prevents the installed native RDKit DLL from loading. The WASM service covers the verified calculations and template reactions. Native conformer generation, scaffold splitting and reactant-to-product atom mapping require a compatible native RDKit runtime. Browser and adapter outputs retain the available method and version.
- **Docking and biological inference.** Pocket geometry is calculated locally. Receptor and ligand preparation, docking, pose scoring, richer interactions, generation, biological activity/selectivity, endpoint-specific ADMET/toxicity and synthesis prediction need suitable validated models or engines. AutoDock Vina/Meeko and de novo pocket predictors are not bundled. The existing adapter can accept a raw receptor plus the derived pocket, with preparation owned by the connected engine. PK/PD here is a declared-parameter simulation. Live biological predictions and clinical interpretation require independent evidence.
- **Coverage and models.** PubChem, ChEMBL, UniProt, RCSB and AlphaFold are the current discovery sources. BindingDB remains a reference path. DrugBank, ZINC, PubMed, NCBI and Ensembl connectors, direct MOL2 and PDB ligand import, and commercial dataset access remain open. Hosted assistant execution and streamed replies remain unverified. Classification, GPU architectures and pretrained/foundation weights are additional integrations.
- **Continuous learning boundary.** Users review observations, select a dataset release and request a training job. Automatic retraining, scheduled releases, and deployment of a newly trained model as an independently validated release require further integration and review.
