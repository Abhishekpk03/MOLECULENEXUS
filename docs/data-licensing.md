# Public data, attribution and licensing

The repository contains a source manifest and a declared coordinate test fixture. It does not bundle proprietary product assets, commercial model weights, paid reaction databases or a downloaded pharmaceutical assay dataset.

| Source | Use | Attribution and redistribution boundary |
|---|---|---|
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) / [PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest) | Compound identity, SMILES, identifiers and source-linked structures | Retain the PubChem CID, retrieval time and contributing source references. PubChem records include third-party contributions; check source terms for redistribution rather than assuming every upstream asset has one blanket license. |
| [wwPDB](https://www.wwpdb.org/about/agreement) / [RCSB 1M17](https://www.rcsb.org/structure/1M17) | Experimental protein structure | Archive structural data are distributed under the wwPDB data-use policy/CC0. Cite accession 1M17 and its primary publication and preserve original file hashes. Software and website assets have separate terms. |
| [ChEMBL](https://www.ebi.ac.uk/chembl/) / [downloads](https://www.ebi.ac.uk/chembl/downloads) | Source-reported target assays and dataset references | ChEMBL data use CC BY-SA 3.0 terms; retain release, activity/assay IDs, source references and attribution/share-alike obligations for redistributed datasets. Verify current release terms before distribution. |
| [BindingDB](https://www.bindingdb.org/) | User-supplied source reference | A dedicated BindingDB importer is not connected in this build. Preserve record identifiers, underlying publications and the downloaded file's stated use terms when manually importing. |
| `data/fixtures/ethanol.mol` | Native molecular-file and coordinate workflow tests | An explicitly constructed connectivity/coordinate fixture. It is not a measured ethanol conformer or pharmaceutical benchmark ligand and carries no experimental property values. |

Imports record provenance, identifiers, timestamps, model/dataset/workflow versions and source hashes when available. Null values represent unavailable data, never zero activity or zero toxicity. Users must be authorized to upload institutional or laboratory files.

The fifteen source names are Erlotinib, Gefitinib, Osimertinib, Lapatinib, Afatinib, Dacomitinib, Vandetanib, Icotinib, Neratinib, Canertinib, Pelitinib, Nazartinib, Rociletinib, Olmutinib and Lazertinib. Their initial source links are search/compound references; exact salt/state/identifier verification is pending retrieval. Presence in the manifest is not proof of identical target selectivity or clinical indication.

## Workflow references and originality

The user supplied AIDDISON, SYNTHIA, LiveDesign, Chemistry42, Nanome, PostEra Manifold, RosettaVS, AdaptiveFlow, Atinary SDLabs, Pharma.AI and LabClaw as workflow references. No proprietary branding, layouts, text, code or assets were imported. The restricted host could not retrieve and study their public pages during this build. The application uses general research workflow principles: target context, structure-centric workspaces, model evidence, route alternatives, multi-objective selection and explicit human review. A source-by-source comparative study remains unverified; no claim of such research is made.

Frontend and scientific dependencies retain their own package licenses. A software bill of materials and formal third-party license review should be generated from a dependency-complete deployment lockfile before distribution. No repository-wide license is inferred for the owner's newly created application code.
