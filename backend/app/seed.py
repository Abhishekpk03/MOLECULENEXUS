import json
import secrets
from pathlib import Path
from sqlalchemy import select
from .config import get_settings
from .database import SessionLocal
from .models import Dataset, ModelVersion, Molecule, MoleculeVersion, Notification, Organisation, Pocket, Project, ProjectMember, Protein, Role, ScientificModel, Target, User
from .repository import provenance
from .science.services import SERVICE_DEFINITIONS, capabilities
from .security import ROLE_PERMISSIONS, audit, password_hash


DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
if not DATA_ROOT.exists():
    DATA_ROOT = Path(__file__).resolve().parents[2].parent / "data"


def seed() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        for role_name, permissions in ROLE_PERMISSIONS.items():
            if db.scalar(select(Role).where(Role.name == role_name)) is None:
                db.add(Role(name=role_name, permissions=sorted(permissions)))
        db.flush()
        existing_organisation = db.scalar(select(Organisation).limit(1))
        if existing_organisation is not None:
            local_services = {"descriptors", "fingerprints", "conformers"}
            local_capabilities = {cap.service: cap for cap in capabilities() if cap.service in local_services}
            for model in db.scalars(select(ScientificModel).where(ScientificModel.service.in_(local_services))):
                capability = local_capabilities[model.service]
                model.status = capability.status.value
                if capability.status.value != "CONNECTED":
                    continue
                existing = db.scalar(select(ModelVersion).where(ModelVersion.model_id == model.id, ModelVersion.version == capability.version))
                if existing is None:
                    author = db.scalar(select(User).where(User.organisation_id == model.organisation_id, User.role == "administrator").limit(1))
                    prov = provenance(db, author, model.project_id, "Installed RDKit deterministic engine", model.service, "computational_calculation", model_version=capability.version)
                    db.add(ModelVersion(organisation_id=model.organisation_id, project_id=model.project_id, model_id=model.id, version=capability.version,
                                        validation={"kind": "deterministic_calculation"}, deployment_status="connected", validation_status="computational_calculation", provenance_id=prov.id))
                    audit(db, author, "model.local_engine_registered", "model", model.id, {"version": capability.version, "system_execution": True}, model.project_id)
                for old_version in db.scalars(select(ModelVersion).where(ModelVersion.model_id == model.id, ModelVersion.version != capability.version, ModelVersion.deployment_status == "connected")):
                    old_version.deployment_status = "superseded"
            db.commit()
            return
        if settings.production and not settings.bootstrap_password:
            raise RuntimeError("Set NEXUS_BOOTSTRAP_PASSWORD for the initial administrator.")
        organisation = Organisation(name="MolecuLens Research", retention_days=settings.retention_days)
        db.add(organisation)
        db.flush()
        password = settings.bootstrap_password or secrets.token_urlsafe(20)
        user = User(organisation_id=organisation.id, email=settings.bootstrap_email.lower(), name="Research Administrator", password_hash=password_hash(password), role="administrator")
        db.add(user)
        db.flush()
        if not settings.production and not settings.bootstrap_password:
            credentials_path = Path("runtime/bootstrap.json")
            credentials_path.parent.mkdir(exist_ok=True)
            credentials_path.write_text(json.dumps({"email": user.email, "password": password, "notice": "Local development credentials. Rotate before shared deployment."}, indent=2))
        if settings.seed_benchmark:
            manifest = json.loads((DATA_ROOT / "egfr-benchmark.json").read_text())
            project = Project(organisation_id=organisation.id, name=manifest["name"], disease_area="Oncology · public benchmark", description=manifest["description"],
                              objectives={"primary_property": "pIC50", "safety_filter": "Measured toxicity evidence required before experimental approval", "diversity": "Scaffold-aware portfolio"}, owner_id=user.id)
            db.add(project)
            db.flush()
            db.add(ProjectMember(organisation_id=organisation.id, project_id=project.id, user_id=user.id, role="lead"))
            target_info = manifest["target"]
            target_provenance = provenance(db, user, project.id, target_info["source_url"], "1M17", "awaiting_source", target_version="1", dataset_version=manifest["version"], license="PDB archive data. Review wwPDB usage policies.")
            target = Target(organisation_id=organisation.id, project_id=project.id, name=target_info["name"], symbol=target_info["symbol"], family=target_info["family"],
                            organism=target_info["organism"], uniprot_id=target_info["uniprot_id"], description="EGFR kinase-domain structural benchmark. Import 1M17 to inspect experimental atomic coordinates.",
                            provenance_id=target_provenance.id, validation_status="awaiting_source", confidence="Source retrieval pending",
                            evidence=[{"source": target_info["source_url"], "type": "structure source", "status": "awaiting_source"}])
            db.add(target)
            db.flush()
            db.add(Protein(organisation_id=organisation.id, project_id=project.id, target_id=target.id, name="EGFR kinase domain · 1M17", pdb_id="1M17", provenance_id=target_provenance.id, validation_status="awaiting_source"))
            dataset = Dataset(organisation_id=organisation.id, project_id=project.id, name=manifest["name"], version=manifest["version"], source_url="https://www.ebi.ac.uk/chembl/",
                              license="Public-source manifest. Verify upstream record licensing on import.", record_count=len(manifest["ligands"]), provenance_id=target_provenance.id, validation_status="awaiting_source")
            db.add(dataset)
            for ligand in manifest["ligands"]:
                record_provenance = provenance(db, user, project.id, ligand["source_url"], ligand["name"], "awaiting_source", molecule_version="1", target_version="1", dataset_version=manifest["version"],
                                               details={"kind": "public-source manifest", "structure_verified": False, "measurements_available": False})
                molecule = Molecule(organisation_id=organisation.id, project_id=project.id, registry_id=ligand["registry_id"], name=ligand["name"], source_url=ligand["source_url"],
                                    tags=["EGFR source manifest"], collections=["Public EGFR benchmark"], status="awaiting_source", validation_status="awaiting_source", provenance_id=record_provenance.id)
                db.add(molecule)
                db.flush()
                db.add(MoleculeVersion(organisation_id=organisation.id, project_id=project.id, molecule_id=molecule.id, version=1, author_id=user.id, provenance_id=record_provenance.id,
                                       validation_status="awaiting_source", reason="Source manifest registration. Structure and assays await verified import."))
            capability_map = {cap.service: cap for cap in capabilities()}
            for service, (name, properties, description) in SERVICE_DEFINITIONS.items():
                capability = capability_map[service]
                model_provenance = provenance(db, user, project.id, "MolecuLens Nexus service interface", service, "unvalidated", model_version=capability.version or "unconfigured",
                                             details={"integration_status": capability.status.value})
                model = ScientificModel(organisation_id=organisation.id, project_id=project.id, name=name, family="Deterministic cheminformatics" if service in {"descriptors", "fingerprints", "conformers"} else "Versioned service interface",
                                        service=service, supported_properties=properties, description=description, status=capability.status.value, provenance_id=model_provenance.id)
                db.add(model)
                db.flush()
                local_available = capability.status.value == "CONNECTED" and service in {"descriptors", "fingerprints", "conformers"}
                db.add(ModelVersion(organisation_id=organisation.id, project_id=project.id, model_id=model.id, version=capability.version or "unconfigured",
                                    validation={"kind": "deterministic_calculation"} if local_available else {}, deployment_status="connected" if local_available else "unavailable",
                                    provenance_id=model_provenance.id, validation_status="computational_calculation" if local_available else "unvalidated"))
            db.add(Notification(organisation_id=organisation.id, user_id=user.id, project_id=project.id, title="Verify the benchmark sources", message="15 public compound source entries are registered. Import public records or upload molecular files to begin scientific evaluation.", href="/molecules"))
            audit(db, user, "benchmark.seeded", "project", project.id, {"manifest_version": manifest["version"], "source_entries": 15, "fabricated_measurements": 0}, project.id)
        db.commit()
