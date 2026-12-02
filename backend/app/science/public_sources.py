from urllib.parse import quote
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import get_settings
from ..models import Assay, Conformer, Molecule, MoleculeVersion, Protein, User
from ..repository import current_molecule_version, provenance
from ..storage import storage
from .chemistry import RDKIT_AVAILABLE, chemical_files, parse_mol_coordinates, parse_pdb, profile_smiles


def import_pubchem(db: Session, user: User, molecule: Molecule) -> dict:
    if molecule.smiles is not None:
        return {"status": "completed" if molecule.pubchem_cid else "unavailable", "message": "A molecular structure is already registered. Import a distinct source record to preserve this version's identity."}
    if not get_settings().enable_public_downloads:
        return {"status": "unavailable", "message": "Public-source downloads are disabled. Enable them on a network-enabled host or upload a source file."}
    name = quote(molecule.name, safe="")
    base = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{name}"
    with httpx.Client(timeout=25, follow_redirects=True) as client:
        response = client.get(f"{base}/property/IsomericSMILES,InChIKey,MolecularFormula,MolecularWeight/JSON")
        response.raise_for_status()
        properties = response.json()["PropertyTable"]["Properties"]
        if len(properties) != 1:
            return {"status": "unavailable", "message": "Source lookup is ambiguous. Import a record with an explicit CID."}
        record = properties[0]
        smiles = record.get("SMILES") or record.get("IsomericSMILES") or record.get("ConnectivitySMILES")
        if not smiles or not record.get("InChIKey"):
            return {"status": "unavailable", "message": "The source response did not contain a verifiable structure and InChIKey."}
        profile = profile_smiles(smiles)
        if profile.get("inchikey") and profile["inchikey"] != record["InChIKey"]:
            return {"status": "failed", "message": "Source InChIKey and RDKit structure identity disagree."}
        molecule.smiles = profile["smiles"]
        molecule.inchikey = record["InChIKey"]
        molecule.formula = record["MolecularFormula"]
        molecule.molecular_weight = float(record["MolecularWeight"])
        molecule.pubchem_cid = record["CID"]
        molecule.descriptors = profile.get("descriptors", {})
        molecule.scaffold = profile.get("scaffold")
        molecule.status = "registered"
        molecule.validation_status = "source_verified" if not RDKIT_AVAILABLE else "chemical_identity_validated"
        record_provenance = provenance(db, user, molecule.project_id, f"https://pubchem.ncbi.nlm.nih.gov/compound/{record['CID']}", str(record["CID"]), molecule.validation_status,
                                      molecule_version=str(molecule.current_version), license="PubChem source-specific attribution and usage terms.", details={"response": record})
        molecule.provenance_id = record_provenance.id
        version = current_molecule_version(db, molecule)
        version.smiles = molecule.smiles
        version.provenance_id = record_provenance.id
        version.validation_status = molecule.validation_status
        version.profile = {**profile, "inchikey": molecule.inchikey, "formula": molecule.formula, "molecular_weight": molecule.molecular_weight}
        for dimension in ("2d", "3d"):
            file_response = client.get(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{record['CID']}/SDF?record_type={dimension}")
            if file_response.status_code != 200:
                continue
            parse_mol_coordinates(file_response.text)
            stored = storage.put(db, user, file_response.content, f"{molecule.registry_id}-{dimension}.sdf", molecule.project_id, "chemical/x-mdl-sdfile")
            if dimension == "3d":
                existing = db.scalar(select(Conformer).where(Conformer.molecule_version_id == version.id, Conformer.object_key == stored.key))
                if existing is None:
                    db.add(Conformer(organisation_id=user.organisation_id, project_id=molecule.project_id, molecule_version_id=version.id, object_key=stored.key,
                                     method="PubChem computed 3D conformer", provenance_id=record_provenance.id, validation_status="computational_conformer"))
            else:
                version.sdf_key = stored.key
        if RDKIT_AVAILABLE:
            files = chemical_files(molecule.smiles)
            version.svg_key = storage.put(db, user, files["svg"], f"{molecule.registry_id}.svg", molecule.project_id, "image/svg+xml").key
    return {"status": "completed", "molecule_id": molecule.id, "cid": molecule.pubchem_cid, "message": "Public structure and identity imported. Activity and ADMET require independent source records."}


def import_pdb(db: Session, user: User, protein: Protein) -> dict:
    if not get_settings().enable_public_downloads:
        return {"status": "unavailable", "message": "PDB download is disabled. Upload a public PDB file or enable downloads on a network-enabled host."}
    if protein.pdb_id is None or len(protein.pdb_id) != 4 or not protein.pdb_id.isalnum():
        return {"status": "failed", "message": "A valid PDB accession is required."}
    source = f"https://files.rcsb.org/download/{protein.pdb_id.upper()}.pdb"
    response = httpx.get(source, timeout=30)
    response.raise_for_status()
    parsed = parse_pdb(response.text)
    record_provenance = provenance(db, user, protein.project_id, source, protein.pdb_id, "source_verified", content_hash=__import__("hashlib").sha256(response.content).hexdigest(), license="wwPDB archive usage policies.")
    stored = storage.put(db, user, response.content, f"{protein.pdb_id}.pdb", protein.project_id, "chemical/x-pdb")
    protein.object_key, protein.atom_count, protein.chain_ids = stored.key, parsed["atom_count"], parsed["chain_ids"]
    protein.status, protein.validation_status, protein.provenance_id = "connected", "source_verified", record_provenance.id
    return {"status": "completed", "protein_id": protein.id, "atoms": parsed["atom_count"], "message": "Public PDB coordinates imported."}
