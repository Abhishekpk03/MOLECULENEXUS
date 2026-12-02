-- MolecuLens Nexus PostgreSQL schema at Alembic head

CREATE TABLE organisations (
	name VARCHAR(200) NOT NULL, 
	retention_days INTEGER NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE roles (
	name VARCHAR(64) NOT NULL, 
	permissions JSON NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE users (
	email VARCHAR(320) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	password_hash TEXT NOT NULL, 
	role VARCHAR(64) NOT NULL, 
	active BOOLEAN NOT NULL, 
	preferences JSON NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	FOREIGN KEY(role) REFERENCES roles (name), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE auth_sessions (
	user_id VARCHAR(64) NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	csrf_hash VARCHAR(64) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked BOOLEAN NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	UNIQUE (token_hash), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE integration_secrets (
	service VARCHAR(100) NOT NULL, 
	encrypted_value TEXT NOT NULL, 
	updated_by VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organisation_id, service), 
	FOREIGN KEY(updated_by) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE projects (
	name VARCHAR(200) NOT NULL, 
	disease_area VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	objectives JSON NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	workflow_version VARCHAR(64) NOT NULL, 
	owner_id VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE audit_events (
	project_id VARCHAR(64), 
	user_id VARCHAR(64), 
	action VARCHAR(100) NOT NULL, 
	resource_type VARCHAR(100) NOT NULL, 
	resource_id VARCHAR(64) NOT NULL, 
	details JSON NOT NULL, 
	previous_hash VARCHAR(64), 
	event_hash VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE notifications (
	user_id VARCHAR(64), 
	project_id VARCHAR(64), 
	title VARCHAR(200) NOT NULL, 
	message TEXT NOT NULL, 
	href VARCHAR(200) NOT NULL, 
	read BOOLEAN NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE project_members (
	project_id VARCHAR(64) NOT NULL, 
	user_id VARCHAR(64) NOT NULL, 
	role VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (project_id, user_id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE provenance (
	source TEXT NOT NULL, 
	source_identifier VARCHAR(300) NOT NULL, 
	source_timestamp VARCHAR(64), 
	user_id VARCHAR(64), 
	project_id VARCHAR(64), 
	molecule_version VARCHAR(64), 
	target_version VARCHAR(64), 
	model_version VARCHAR(64), 
	dataset_version VARCHAR(64), 
	workflow_version VARCHAR(64) NOT NULL, 
	validation_status VARCHAR(64) NOT NULL, 
	license TEXT NOT NULL, 
	content_hash VARCHAR(64), 
	details JSON NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE research_threads (
	project_id VARCHAR(64) NOT NULL, 
	user_id VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE research_workspaces (
	project_id VARCHAR(64) NOT NULL, 
	user_id VARCHAR(64) NOT NULL, 
	selection JSON NOT NULL, 
	revision INTEGER NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, project_id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE stored_objects (
	project_id VARCHAR(64), 
	key VARCHAR(200) NOT NULL, 
	filename VARCHAR(200) NOT NULL, 
	media_type VARCHAR(100) NOT NULL, 
	size INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	uploaded_by VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (key), 
	FOREIGN KEY(uploaded_by) REFERENCES users (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE approvals (
	resource_type VARCHAR(64) NOT NULL, 
	resource_id VARCHAR(64) NOT NULL, 
	decision VARCHAR(64) NOT NULL, 
	reason TEXT NOT NULL, 
	reviewer_id VARCHAR(64) NOT NULL, 
	signature VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(reviewer_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE datasets (
	name VARCHAR(200) NOT NULL, 
	version VARCHAR(64) NOT NULL, 
	source_url TEXT NOT NULL, 
	license TEXT NOT NULL, 
	record_count INTEGER, 
	status VARCHAR(64) NOT NULL, 
	content_hash VARCHAR(64), 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE jobs (
	kind VARCHAR(100) NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	input JSON NOT NULL, 
	output JSON, 
	error TEXT, 
	progress INTEGER NOT NULL, 
	attempts INTEGER NOT NULL, 
	max_attempts INTEGER NOT NULL, 
	idempotency_key VARCHAR(200), 
	lease_owner VARCHAR(64), 
	lease_expires_at TIMESTAMP WITH TIME ZONE, 
	cancel_requested BOOLEAN NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	requested_by VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organisation_id, idempotency_key), 
	FOREIGN KEY(requested_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE models (
	name VARCHAR(200) NOT NULL, 
	family VARCHAR(200) NOT NULL, 
	supported_properties JSON NOT NULL, 
	service VARCHAR(64) NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	description TEXT NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE molecules (
	registry_id VARCHAR(64) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	smiles TEXT, 
	inchikey VARCHAR(64), 
	formula VARCHAR(200), 
	molecular_weight FLOAT, 
	scaffold TEXT, 
	tags JSON NOT NULL, 
	collections JSON NOT NULL, 
	current_version INTEGER NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	pubchem_cid INTEGER, 
	source_url TEXT, 
	descriptors JSON NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organisation_id, registry_id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE reactions (
	name VARCHAR(200) NOT NULL, 
	reactants JSON NOT NULL, 
	products JSON NOT NULL, 
	catalysts JSON NOT NULL, 
	solvent VARCHAR(200), 
	temperature_c FLOAT, 
	pressure_bar FLOAT, 
	duration_hours FLOAT, 
	conditions JSON NOT NULL, 
	evidence JSON NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	reviewed_by VARCHAR(64), 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE reports (
	name VARCHAR(200) NOT NULL, 
	format VARCHAR(16) NOT NULL, 
	snapshot JSON NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	object_key VARCHAR(200), 
	created_by VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE research_turns (
	thread_id VARCHAR(64) NOT NULL, 
	prompt TEXT NOT NULL, 
	reply TEXT NOT NULL, 
	provider VARCHAR(100) NOT NULL, 
	context JSON NOT NULL, 
	proposal JSON, 
	job_ids JSON NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(thread_id) REFERENCES research_threads (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE targets (
	name VARCHAR(200) NOT NULL, 
	symbol VARCHAR(64) NOT NULL, 
	family VARCHAR(200) NOT NULL, 
	organism VARCHAR(200) NOT NULL, 
	uniprot_id VARCHAR(64), 
	version VARCHAR(64) NOT NULL, 
	description TEXT NOT NULL, 
	mutations JSON NOT NULL, 
	evidence JSON NOT NULL, 
	confidence VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE dataset_artifacts (
	dataset_id VARCHAR(64) NOT NULL, 
	raw_key VARCHAR(200) NOT NULL, 
	records_key VARCHAR(200) NOT NULL, 
	quality JSON NOT NULL, 
	split JSON NOT NULL, 
	processing JSON NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (dataset_id), 
	FOREIGN KEY(dataset_id) REFERENCES datasets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE model_versions (
	model_id VARCHAR(64) NOT NULL, 
	version VARCHAR(64) NOT NULL, 
	dataset_id VARCHAR(64), 
	validation JSON NOT NULL, 
	calibration JSON NOT NULL, 
	applicability JSON NOT NULL, 
	runtime_seconds FLOAT, 
	cost_usd FLOAT, 
	deployment_status VARCHAR(64) NOT NULL, 
	artifact_key VARCHAR(200), 
	drift JSON NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (model_id, version), 
	FOREIGN KEY(model_id) REFERENCES models (id), 
	FOREIGN KEY(dataset_id) REFERENCES datasets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE molecule_versions (
	molecule_id VARCHAR(64) NOT NULL, 
	version INTEGER NOT NULL, 
	smiles TEXT, 
	mol_key VARCHAR(200), 
	sdf_key VARCHAR(200), 
	svg_key VARCHAR(200), 
	reason TEXT NOT NULL, 
	author_id VARCHAR(64) NOT NULL, 
	profile JSON NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (molecule_id, version), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(author_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE proteins (
	target_id VARCHAR(64) NOT NULL, 
	pdb_id VARCHAR(64), 
	name VARCHAR(200) NOT NULL, 
	object_key VARCHAR(200), 
	format VARCHAR(16) NOT NULL, 
	resolution FLOAT, 
	chain_ids JSON NOT NULL, 
	atom_count INTEGER, 
	status VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE retrosynthetic_routes (
	reaction_id VARCHAR(64), 
	molecule_id VARCHAR(64), 
	steps JSON NOT NULL, 
	starting_materials JSON NOT NULL, 
	confidence FLOAT, 
	cost_usd FLOAT, 
	status VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(reaction_id) REFERENCES reactions (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE target_sequences (
	target_id VARCHAR(64) NOT NULL, 
	accession VARCHAR(32), 
	label VARCHAR(200) NOT NULL, 
	length INTEGER NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	object_key VARCHAR(200) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (target_id, content_hash), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE assays (
	molecule_id VARCHAR(64) NOT NULL, 
	molecule_version_id VARCHAR(64) NOT NULL, 
	target_id VARCHAR(64), 
	assay_type VARCHAR(200) NOT NULL, 
	property VARCHAR(100) NOT NULL, 
	value FLOAT, 
	unit VARCHAR(64) NOT NULL, 
	relation VARCHAR(16) NOT NULL, 
	source_id VARCHAR(200) NOT NULL, 
	conditions JSON NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(molecule_version_id) REFERENCES molecule_versions (id), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE candidates (
	molecule_id VARCHAR(64) NOT NULL, 
	molecule_version_id VARCHAR(64) NOT NULL, 
	category VARCHAR(64) NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	scientific_reason TEXT NOT NULL, 
	rank INTEGER, 
	scores JSON NOT NULL, 
	approved_by VARCHAR(64), 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (project_id, molecule_id, molecule_version_id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(molecule_version_id) REFERENCES molecule_versions (id), 
	FOREIGN KEY(approved_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE conformers (
	molecule_version_id VARCHAR(64) NOT NULL, 
	protein_id VARCHAR(64), 
	object_key VARCHAR(200) NOT NULL, 
	method VARCHAR(200) NOT NULL, 
	energy FLOAT, 
	energy_unit VARCHAR(64), 
	seed INTEGER, 
	is_docking_pose BOOLEAN NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_version_id) REFERENCES molecule_versions (id), 
	FOREIGN KEY(protein_id) REFERENCES proteins (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE pockets (
	protein_id VARCHAR(64) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	residues JSON NOT NULL, 
	center JSON, 
	method VARCHAR(200) NOT NULL, 
	confidence FLOAT, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(protein_id) REFERENCES proteins (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE predictions (
	molecule_id VARCHAR(64) NOT NULL, 
	molecule_version_id VARCHAR(64) NOT NULL, 
	target_id VARCHAR(64), 
	model_version_id VARCHAR(64), 
	job_id VARCHAR(64), 
	property VARCHAR(100) NOT NULL, 
	value FLOAT, 
	unit VARCHAR(64) NOT NULL, 
	confidence FLOAT, 
	uncertainty FLOAT, 
	uncertainty_method VARCHAR(200), 
	model_name VARCHAR(200) NOT NULL, 
	model_version VARCHAR(100) NOT NULL, 
	dataset_source TEXT NOT NULL, 
	dataset_version VARCHAR(100) NOT NULL, 
	ood_status VARCHAR(100) NOT NULL, 
	calibration_status VARCHAR(100) NOT NULL, 
	model_disagreement FLOAT, 
	recommended_action TEXT NOT NULL, 
	explanation TEXT NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(molecule_version_id) REFERENCES molecule_versions (id), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(model_version_id) REFERENCES model_versions (id), 
	FOREIGN KEY(job_id) REFERENCES jobs (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE routing_decisions (
	molecule_id VARCHAR(64) NOT NULL, 
	target_id VARCHAR(64), 
	property VARCHAR(100) NOT NULL, 
	selected_model_version_id VARCHAR(64), 
	evidence JSON NOT NULL, 
	explanation TEXT NOT NULL, 
	override_reason TEXT, 
	overridden_by VARCHAR(64), 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(selected_model_version_id) REFERENCES model_versions (id), 
	FOREIGN KEY(overridden_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE admet_results (
	molecule_id VARCHAR(64) NOT NULL, 
	prediction_id VARCHAR(64), 
	property VARCHAR(100) NOT NULL, 
	value FLOAT, 
	unit VARCHAR(64) NOT NULL, 
	evidence_kind VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(prediction_id) REFERENCES predictions (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE experiments (
	experiment_id VARCHAR(64) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	molecule_id VARCHAR(64) NOT NULL, 
	molecule_version_id VARCHAR(64) NOT NULL, 
	target_id VARCHAR(64), 
	prediction_id VARCHAR(64), 
	candidate_id VARCHAR(64), 
	property VARCHAR(100) NOT NULL, 
	unit VARCHAR(64) NOT NULL, 
	scientific_reason TEXT NOT NULL, 
	expected_information_gain FLOAT, 
	cost_usd FLOAT, 
	duration_hours FLOAT, 
	risk TEXT NOT NULL, 
	protocol TEXT NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	proposed_by VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organisation_id, experiment_id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(molecule_version_id) REFERENCES molecule_versions (id), 
	FOREIGN KEY(target_id) REFERENCES targets (id), 
	FOREIGN KEY(prediction_id) REFERENCES predictions (id), 
	FOREIGN KEY(candidate_id) REFERENCES candidates (id), 
	FOREIGN KEY(proposed_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE toxicity_results (
	molecule_id VARCHAR(64) NOT NULL, 
	prediction_id VARCHAR(64), 
	endpoint VARCHAR(200) NOT NULL, 
	value FLOAT, 
	unit VARCHAR(64) NOT NULL, 
	evidence_kind VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(molecule_id) REFERENCES molecules (id), 
	FOREIGN KEY(prediction_id) REFERENCES predictions (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE uncertainty (
	prediction_id VARCHAR(64) NOT NULL, 
	method VARCHAR(200) NOT NULL, 
	epistemic FLOAT, 
	aleatoric FLOAT, 
	lower_bound FLOAT, 
	upper_bound FLOAT, 
	coverage FLOAT, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(prediction_id) REFERENCES predictions (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE experiment_results (
	experiment_id VARCHAR(64) NOT NULL, 
	replicate INTEGER NOT NULL, 
	value FLOAT NOT NULL, 
	unit VARCHAR(64) NOT NULL, 
	quality_status VARCHAR(64) NOT NULL, 
	instrument_key VARCHAR(200), 
	notes TEXT NOT NULL, 
	submitted_by VARCHAR(64) NOT NULL, 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (experiment_id, replicate), 
	FOREIGN KEY(experiment_id) REFERENCES experiments (id), 
	FOREIGN KEY(submitted_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE TABLE feedback_events (
	experiment_id VARCHAR(64) NOT NULL, 
	result_id VARCHAR(64) NOT NULL, 
	prediction_id VARCHAR(64), 
	error FLOAT, 
	unit VARCHAR(64) NOT NULL, 
	status VARCHAR(64) NOT NULL, 
	action TEXT NOT NULL, 
	reviewed_by VARCHAR(64), 
	project_id VARCHAR(64), 
	provenance_id VARCHAR(64), 
	validation_status VARCHAR(64) NOT NULL, 
	organisation_id VARCHAR(64) NOT NULL, 
	id VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES experiments (id), 
	UNIQUE (result_id), 
	FOREIGN KEY(result_id) REFERENCES experiment_results (id), 
	FOREIGN KEY(prediction_id) REFERENCES predictions (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(provenance_id) REFERENCES provenance (id), 
	FOREIGN KEY(organisation_id) REFERENCES organisations (id)
);

CREATE INDEX ix_organisations_created_at ON organisations (created_at);

CREATE INDEX ix_roles_created_at ON roles (created_at);

CREATE INDEX ix_users_created_at ON users (created_at);

CREATE INDEX ix_users_organisation_id ON users (organisation_id);

CREATE INDEX ix_auth_sessions_created_at ON auth_sessions (created_at);

CREATE INDEX ix_auth_sessions_expires_at ON auth_sessions (expires_at);

CREATE INDEX ix_auth_sessions_organisation_id ON auth_sessions (organisation_id);

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE INDEX ix_integration_secrets_created_at ON integration_secrets (created_at);

CREATE INDEX ix_integration_secrets_organisation_id ON integration_secrets (organisation_id);

CREATE INDEX ix_projects_created_at ON projects (created_at);

CREATE INDEX ix_projects_organisation_id ON projects (organisation_id);

CREATE INDEX ix_audit_events_action ON audit_events (action);

CREATE INDEX ix_audit_events_created_at ON audit_events (created_at);

CREATE INDEX ix_audit_events_organisation_id ON audit_events (organisation_id);

CREATE INDEX ix_audit_events_project_id ON audit_events (project_id);

CREATE INDEX ix_notifications_created_at ON notifications (created_at);

CREATE INDEX ix_notifications_organisation_id ON notifications (organisation_id);

CREATE INDEX ix_project_members_created_at ON project_members (created_at);

CREATE INDEX ix_project_members_organisation_id ON project_members (organisation_id);

CREATE INDEX ix_project_members_project_id ON project_members (project_id);

CREATE INDEX ix_provenance_created_at ON provenance (created_at);

CREATE INDEX ix_provenance_organisation_id ON provenance (organisation_id);

CREATE INDEX ix_research_threads_created_at ON research_threads (created_at);

CREATE INDEX ix_research_threads_organisation_id ON research_threads (organisation_id);

CREATE INDEX ix_research_threads_project_id ON research_threads (project_id);

CREATE INDEX ix_research_threads_user_id ON research_threads (user_id);

CREATE INDEX ix_research_workspaces_created_at ON research_workspaces (created_at);

CREATE INDEX ix_research_workspaces_organisation_id ON research_workspaces (organisation_id);

CREATE INDEX ix_research_workspaces_project_id ON research_workspaces (project_id);

CREATE INDEX ix_research_workspaces_user_id ON research_workspaces (user_id);

CREATE INDEX ix_stored_objects_created_at ON stored_objects (created_at);

CREATE INDEX ix_stored_objects_organisation_id ON stored_objects (organisation_id);

CREATE INDEX ix_approvals_created_at ON approvals (created_at);

CREATE INDEX ix_approvals_organisation_id ON approvals (organisation_id);

CREATE INDEX ix_approvals_project_id ON approvals (project_id);

CREATE INDEX ix_approvals_resource_id ON approvals (resource_id);

CREATE INDEX ix_approvals_resource_type ON approvals (resource_type);

CREATE INDEX ix_datasets_created_at ON datasets (created_at);

CREATE INDEX ix_datasets_organisation_id ON datasets (organisation_id);

CREATE INDEX ix_datasets_project_id ON datasets (project_id);

CREATE INDEX ix_jobs_created_at ON jobs (created_at);

CREATE INDEX ix_jobs_kind ON jobs (kind);

CREATE INDEX ix_jobs_organisation_id ON jobs (organisation_id);

CREATE INDEX ix_jobs_project_id ON jobs (project_id);

CREATE INDEX ix_jobs_status ON jobs (status);

CREATE INDEX ix_models_created_at ON models (created_at);

CREATE INDEX ix_models_organisation_id ON models (organisation_id);

CREATE INDEX ix_models_project_id ON models (project_id);

CREATE INDEX ix_models_service ON models (service);

CREATE INDEX ix_molecules_created_at ON molecules (created_at);

CREATE INDEX ix_molecules_inchikey ON molecules (inchikey);

CREATE INDEX ix_molecules_name ON molecules (name);

CREATE INDEX ix_molecules_organisation_id ON molecules (organisation_id);

CREATE INDEX ix_molecules_project_id ON molecules (project_id);

CREATE INDEX ix_reactions_created_at ON reactions (created_at);

CREATE INDEX ix_reactions_organisation_id ON reactions (organisation_id);

CREATE INDEX ix_reactions_project_id ON reactions (project_id);

CREATE INDEX ix_reports_created_at ON reports (created_at);

CREATE INDEX ix_reports_organisation_id ON reports (organisation_id);

CREATE INDEX ix_reports_project_id ON reports (project_id);

CREATE INDEX ix_research_turns_created_at ON research_turns (created_at);

CREATE INDEX ix_research_turns_organisation_id ON research_turns (organisation_id);

CREATE INDEX ix_research_turns_thread_id ON research_turns (thread_id);

CREATE INDEX ix_targets_created_at ON targets (created_at);

CREATE INDEX ix_targets_organisation_id ON targets (organisation_id);

CREATE INDEX ix_targets_project_id ON targets (project_id);

CREATE INDEX ix_targets_symbol ON targets (symbol);

CREATE INDEX ix_dataset_artifacts_created_at ON dataset_artifacts (created_at);

CREATE INDEX ix_dataset_artifacts_organisation_id ON dataset_artifacts (organisation_id);

CREATE INDEX ix_dataset_artifacts_project_id ON dataset_artifacts (project_id);

CREATE INDEX ix_model_versions_created_at ON model_versions (created_at);

CREATE INDEX ix_model_versions_model_id ON model_versions (model_id);

CREATE INDEX ix_model_versions_organisation_id ON model_versions (organisation_id);

CREATE INDEX ix_model_versions_project_id ON model_versions (project_id);

CREATE INDEX ix_molecule_versions_created_at ON molecule_versions (created_at);

CREATE INDEX ix_molecule_versions_molecule_id ON molecule_versions (molecule_id);

CREATE INDEX ix_molecule_versions_organisation_id ON molecule_versions (organisation_id);

CREATE INDEX ix_molecule_versions_project_id ON molecule_versions (project_id);

CREATE INDEX ix_proteins_created_at ON proteins (created_at);

CREATE INDEX ix_proteins_organisation_id ON proteins (organisation_id);

CREATE INDEX ix_proteins_project_id ON proteins (project_id);

CREATE INDEX ix_proteins_target_id ON proteins (target_id);

CREATE INDEX ix_retrosynthetic_routes_created_at ON retrosynthetic_routes (created_at);

CREATE INDEX ix_retrosynthetic_routes_organisation_id ON retrosynthetic_routes (organisation_id);

CREATE INDEX ix_retrosynthetic_routes_project_id ON retrosynthetic_routes (project_id);

CREATE INDEX ix_target_sequences_created_at ON target_sequences (created_at);

CREATE INDEX ix_target_sequences_organisation_id ON target_sequences (organisation_id);

CREATE INDEX ix_target_sequences_project_id ON target_sequences (project_id);

CREATE INDEX ix_target_sequences_target_id ON target_sequences (target_id);

CREATE INDEX ix_assays_created_at ON assays (created_at);

CREATE INDEX ix_assays_molecule_id ON assays (molecule_id);

CREATE INDEX ix_assays_organisation_id ON assays (organisation_id);

CREATE INDEX ix_assays_project_id ON assays (project_id);

CREATE INDEX ix_candidates_created_at ON candidates (created_at);

CREATE INDEX ix_candidates_molecule_id ON candidates (molecule_id);

CREATE INDEX ix_candidates_organisation_id ON candidates (organisation_id);

CREATE INDEX ix_candidates_project_id ON candidates (project_id);

CREATE INDEX ix_conformers_created_at ON conformers (created_at);

CREATE INDEX ix_conformers_molecule_version_id ON conformers (molecule_version_id);

CREATE INDEX ix_conformers_organisation_id ON conformers (organisation_id);

CREATE INDEX ix_conformers_project_id ON conformers (project_id);

CREATE INDEX ix_pockets_created_at ON pockets (created_at);

CREATE INDEX ix_pockets_organisation_id ON pockets (organisation_id);

CREATE INDEX ix_pockets_project_id ON pockets (project_id);

CREATE INDEX ix_pockets_protein_id ON pockets (protein_id);

CREATE INDEX ix_predictions_created_at ON predictions (created_at);

CREATE INDEX ix_predictions_molecule_id ON predictions (molecule_id);

CREATE INDEX ix_predictions_organisation_id ON predictions (organisation_id);

CREATE INDEX ix_predictions_project_id ON predictions (project_id);

CREATE INDEX ix_predictions_property ON predictions (property);

CREATE INDEX ix_routing_decisions_created_at ON routing_decisions (created_at);

CREATE INDEX ix_routing_decisions_molecule_id ON routing_decisions (molecule_id);

CREATE INDEX ix_routing_decisions_organisation_id ON routing_decisions (organisation_id);

CREATE INDEX ix_routing_decisions_project_id ON routing_decisions (project_id);

CREATE INDEX ix_admet_results_created_at ON admet_results (created_at);

CREATE INDEX ix_admet_results_molecule_id ON admet_results (molecule_id);

CREATE INDEX ix_admet_results_organisation_id ON admet_results (organisation_id);

CREATE INDEX ix_admet_results_project_id ON admet_results (project_id);

CREATE INDEX ix_experiments_created_at ON experiments (created_at);

CREATE INDEX ix_experiments_organisation_id ON experiments (organisation_id);

CREATE INDEX ix_experiments_project_id ON experiments (project_id);

CREATE INDEX ix_toxicity_results_created_at ON toxicity_results (created_at);

CREATE INDEX ix_toxicity_results_molecule_id ON toxicity_results (molecule_id);

CREATE INDEX ix_toxicity_results_organisation_id ON toxicity_results (organisation_id);

CREATE INDEX ix_toxicity_results_project_id ON toxicity_results (project_id);

CREATE INDEX ix_uncertainty_created_at ON uncertainty (created_at);

CREATE INDEX ix_uncertainty_organisation_id ON uncertainty (organisation_id);

CREATE INDEX ix_uncertainty_prediction_id ON uncertainty (prediction_id);

CREATE INDEX ix_uncertainty_project_id ON uncertainty (project_id);

CREATE INDEX ix_experiment_results_created_at ON experiment_results (created_at);

CREATE INDEX ix_experiment_results_experiment_id ON experiment_results (experiment_id);

CREATE INDEX ix_experiment_results_organisation_id ON experiment_results (organisation_id);

CREATE INDEX ix_experiment_results_project_id ON experiment_results (project_id);

CREATE INDEX ix_feedback_events_created_at ON feedback_events (created_at);

CREATE INDEX ix_feedback_events_organisation_id ON feedback_events (organisation_id);

CREATE INDEX ix_feedback_events_project_id ON feedback_events (project_id);
