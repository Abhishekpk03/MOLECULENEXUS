# Scientific interpretation and limitations

MolecuLens Nexus records evidence and researcher decisions. It does not establish clinical efficacy, clinical safety, synthesizability or biological activity from a molecular drawing or administrative approval.

## Evidence classes

- **Source-reported observations** retain the source record, assay definition, relation, units, conditions and molecular/target versions. A public measurement is not automatically an assay-specific validation for another model.
- **Computational calculations** derive deterministic descriptors or coordinates from a structure. Crippen logP is a calculated estimate, not measured partitioning. A conformer is not a bound pose.
- **Computational predictions** must carry property, numeric value/unit, confidence, uncertainty/method, model/dataset versions, applicability, calibration, disagreement, timestamp and next action. Missing reliability fields are explicitly unassessed.
- **Development fixtures** exercise parsing and workflows. The ethanol file and synthetic observation values are declared test fixtures and excluded from scientific learning.
- **Unavailable outputs** contain no substitute numerical result.

The exact product notices are “AI-generated — experimentally unvalidated” and “Computational prediction. Experimental validation required.”

## Benchmark

The seed registers EGFR kinase-domain context, PDB accession 1M17 and 15 public compound source names. SMILES, InChIKey, molecular formula, mass, coordinates and assay measurements are null until verified import. Even a drug name can map to salts, stereoisomers, protonation states or multiple database records; canonical identity must be checked after retrieval. The restricted host has not downloaded 1M17 or verified the full ligand collection.

Imported IC50 values must not be mixed with Ki/Kd, cell proliferation, biochemical enzyme assays or different mutation states. The ChEMBL importer retains source assay fields and only converts eligible positive molar activity records with appropriate relation/endpoint handling. Source QC and scientific curation remain required.

## Molecular geometry

Native MOL/SDF parsing checks V2000 coordinates and bond records. Without RDKit, this does not certify valence, stereochemistry or drug identity. PDB coordinate parsing does not prove protein preparation quality. Missing residues, alternate locations, waters, charges, protonation and covalent inhibitors require an explicit scientific preparation workflow.

The 3D adapter uses actual coordinate files. Pocket proximity is geometry, not validated binding-site assignment. Contact overlays must identify the coordinate SHA-256 and method. Distance and angle measurements are geometric quantities; they are not docking scores or hydrogen-bond energies. Annotation geometry checks reject inconsistent atom mappings and distances, but do not independently validate the underlying interaction model. 3Dmol/WebGL runtime behavior remains unverified in the offline profile.

## Routing, ranking and learning

Model review requires scaffold, temporal, external, source, applicability and calibration evidence. This is a governance gate, not an automatic scientific peer review of uploaded metrics. The router stores evidence and explanations; cached uncertainty and validation records are not a fresh per-molecule estimate unless a model supplies them.

Portfolio objectives require matching declared units, target-compatible predictions, applicability and calibration. Missing hard-filter or objective data excludes a candidate; previous ranks are cleared on reevaluation. A hERG endpoint may be an affinity, concentration, probability or another assay-specific measure. The user must select the exact stored unit and direction rather than infer endpoint meaning from the property name. Pareto non-dominance is not proof of safety. Cost, novelty and starting-material availability need independent evidence.

Active learning currently uses `0.5 * ln(1 + sigma^2 / noise_variance)` in nats under a Gaussian observation model. It accepts calibrated predictive standard deviation and positive assay-supported noise variance in squared matching units, uses a single target context and deduplicates molecular observations. This is a conditional information-gain criterion; it does not implement a general Bayesian experimental-design or clinical-decision system.

Feedback error is observed minus predicted for a pinned molecular version, target, endpoint and unit after accepted QC. Plots separate incompatible endpoint/target/unit groups. Fixture observations have no scientific error or recalibration effect. Recalibration requests never silently retrain or redeploy a model.

## Missing scientific integrations

No validated activity, binding, selectivity, ADMET, toxicity, PK/PD, docking, generation, reaction, retrosynthesis or synthetic-feasibility engine has been supplied. Their interfaces and recorded unavailable outcomes are implemented. Actual calculations require dependencies and model artifacts; actual prediction claims require external validation and experimental evidence. AR/VR, robotic execution and clinical validation are future scope.
