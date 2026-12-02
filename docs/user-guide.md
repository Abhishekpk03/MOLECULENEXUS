# Researcher guide

Sign in with an organisation account and choose a project in the top context bar. Scientific inputs, jobs, approvals and observations are project-scoped. The initial administrator can create accounts and assign project members; institutional SSO is not connected.

## First workflow

1. Open **Projects**, create a disease-area workspace and record its objectives. Assign members before they access its scientific records.
2. Register a **Target** with source attribution. Import an authorized PDB file or request public 1M17 retrieval when networking is enabled. Inspect structural provenance and preparation limitations.
3. Open the **Molecular registry**. Import a source-linked SMILES, MOL or SDF file. Chemical validation, imported coordinates and experimental evidence have distinct states. A source name alone is not a structure.
4. Inspect a **Molecule**. Select its version, view real coordinates, inspect source evidence and compare predictions. The evidence drawer resizes by drag or focused left/right arrow keys. Every modification creates a new molecular version.
5. Use **Model Router** to record a property/target-specific routing decision. With no eligible engine, the explanation tells you which evidence or integration is missing. An available override requires a documented scientific rationale and preserves the original decision.
6. Queue an **Analysis** job or a **Design Studio** request. Track job status separately from the scientific result. Generation proposals stay experimentally unvalidated; parsing a proposal does not prove it satisfies activity or safety objectives.
7. Nominate a version to **Candidates**. Choose exact property units and a target for ranking. Missing hard-filter values exclude a candidate. Inspect the full evidence before human candidate review.
8. In **Experiments**, propose a protocol and scientific reason. Select an optional candidate and pinned prediction; target, property and units are prefilled for matching review. A reviewer explicitly confirms approval inside the application.
9. Upload an observation or CSV with source attribution. A laboratory operator submits results; a reviewer accepts or rejects QC. Declared development fixtures are excluded from scientific learning.
10. Inspect **Feedback**. Compatible QC-accepted observations produce observed-minus-predicted error; comparison plots group matching endpoints, targets and units. Record an assay investigation or recalibration review without silently changing a deployed model.
11. Create a **Report**. HTML, JSON and CSV exports pin scientific versions and preserve unavailable values. JSON retains the complete snapshot; HTML can be printed from the browser.

If a required engine or source is unavailable, the workflow records that state and preserves your inputs. Connect the engine through administrator settings and the documented model review flow before expecting a numeric scientific result.

Computational chemists and administrators can use **Model Observatory → Register model or dataset** to create a model family, dataset release and model version in the active project. Inspect a version's evidence to review its release or verify the engine connection. Missing validation evidence prevents approval; registration alone never enables predictions. Each review starts with a fresh, unchecked human confirmation.

## Page purposes

| Page | Research task |
|---|---|
| Login | Authenticate and recover from invalid credentials. |
| Dashboard | Find the next evidence/approval decision, projects, jobs and service health. |
| Projects / project detail | Manage objectives, members, linked molecular collections and research timeline. |
| Targets / target detail | Register biological context, protein files, pocket evidence and known source assays. |
| Molecules / molecule detail | Search/filter structures, inspect versions, compare up to three molecules and nominate evidence for review. |
| Design Studio | Record target/reference/scaffold/property objectives and inspect generated or modified proposals. |
| Model Observatory | Inspect model families, dataset versions, validation, calibration, OOD, drift and release status. |
| Model Router | Record compatibility-based selection, alternatives, explanation, cost/runtime and overrides. |
| Analysis | Submit molecular computations, inspect persisted job inputs/results and prediction provenance. |
| Virtual Chemistry | Record reactants, hypotheses and conditions; request route evidence and chemistry review. |
| Candidates | Review version-pinned portfolios, hard filters, compatible Pareto objectives and approval. |
| Experiments | Propose/review protocols, upload observations, inspect QC and prediction comparison. |
| Active Learning | Calculate conditional information gain from calibrated Gaussian uncertainty and declared assay noise. |
| Feedback | Review prediction error, source quality and versioned improvement requests. |
| Reports | Generate and export immutable evidence snapshots. |
| Governance | Inspect role permissions, audit chain, approvals, infrastructure and retention policy. |
| Settings | Manage personal density/motion/voice/default-project preferences and administrator integration secrets/accounts. |

## Structures and visual tools

When 3Dmol is installed, the molecule workspace supports genuine coordinate representations, protein/pocket surfaces, atom/residue selection, labels, distances/angles, conformers, docking pose overlays, uncertainty/disagreement annotations, before/after versions and PNG export. Annotation controls require coordinate-matched evidence. Docking needs a prepared protein and chemically validated pose. The offline profile explicitly reports unavailable graphics and offers coordinate inspection; it does not draw a substitute molecule.

Registry checkboxes maintain a two/three-molecule comparison workspace. Each column fetches the selected molecule's detail, current-version assays, descriptors, complete prediction evidence and optional coordinate view. Similarity/substructure searches require RDKit. Tags and collections are version-independent organisational labels; observations and predictions remain version-pinned.

## Commands and keyboard use

Press **Ctrl/Cmd+K** to open command search. Type commands such as “Open molecule MLX-042,” “Show the EGFR binding pocket,” “Compare activity and toxicity,” “Show candidates with low uncertainty,” “Explain why this model was selected,” “Open the synthesis route,” “Add this molecule to review,” “Compare these three candidates” or “Run solubility analysis.” The palette shows its interpretation before important actions. A registry ID must exist; the initial manifest contains MLX-001 through MLX-015.

Voice uses the same interpreter when a compatible browser's Web Speech recognition is available. Speech recognition may use a browser-provided remote service; institutionally review it before sensitive use. Typed commands work without speech recognition. Voice cannot approve laboratory experiments. Product approval requires the reviewer checkbox and rationale.

Use Tab/Shift+Tab for controls, arrow keys for tabs and Escape to close dialogs. Destructive/sensitive product actions use explicit confirmation. Reduced motion and density are available in Settings. Mobile layouts support review and navigation; the release prioritizes desktop scientific workspaces.

## Interpreting states

“Awaiting source” means no verified record was retrieved. “Coordinates parsed” is not chemical identity validation. “AI-generated — experimentally unvalidated” is a proposal label. A “completed” job can contain an unavailable scientific output. Human approval authorizes a workflow step; it does not turn a prediction into experimental evidence. Consult [scientific limitations](scientific-limitations.md) when a value or reliability assessment is missing.
