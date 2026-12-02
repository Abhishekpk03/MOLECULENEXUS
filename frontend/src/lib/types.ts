export type ValidationStatus = string;
export type IntegrationStatus = "CONNECTED" | "SIMULATED FOR DEVELOPMENT" | "AWAITING CREDENTIALS" | "AWAITING SCIENTIFIC VALIDATION" | "BLOCKED" | "FUTURE SCOPE";
export type RecordBase = {
  id: string;
  created_at: string;
  updated_at: string;
  organisation_id: string;
  project_id?: string | null;
  provenance_id?: string | null;
  validation_status?: ValidationStatus;
};
export type PageResult<T> = {
  items: T[];
  total?: number;
  page?: number;
  limit?: number;
};
export type User = RecordBase & {
  email: string;
  name: string;
  role: string;
  active: boolean;
  preferences: Preferences;
};
export type Session = {
  user: User;
  permissions: string[];
};
export type Preferences = {
  reduced_motion?: boolean;
  density?: "comfortable" | "compact";
  default_project_id?: string | null;
  voice_enabled?: boolean;
  saved_views?: Record<string, unknown>[];
};
export type Member = RecordBase & {
  user_id: string;
  role: string;
};
export type Project = RecordBase & {
  name: string;
  disease_area: string;
  description: string;
  objectives: Record<string, unknown>;
  status: string;
  workflow_version: string;
  molecule_count?: number;
  target_count?: number;
  experiment_count?: number;
  candidate_count?: number;
  members?: Member[];
  molecules?: Molecule[];
  targets?: Target[];
  experiments?: Experiment[];
  jobs?: Job[];
  timeline?: AuditEvent[];
};
export type Descriptor = {
  value: number;
  unit: string;
};
export type Provenance = RecordBase & {
  source: string;
  source_identifier: string;
  source_timestamp?: string | null;
  user_id?: string | null;
  molecule_version?: string | null;
  target_version?: string | null;
  model_version?: string | null;
  dataset_version?: string | null;
  workflow_version: string;
  license: string;
  content_hash?: string | null;
  details: Record<string, unknown>;
};
export type MoleculeVersion = RecordBase & {
  molecule_id: string;
  version: number;
  smiles: string | null;
  mol_key: string | null;
  sdf_key: string | null;
  svg_key: string | null;
  reason: string;
  author_id: string;
  profile?: {
    smiles?: string;
    inchikey?: string;
    formula?: string;
    molecular_weight?: number;
    scaffold?: string;
    descriptors?: Record<string, Descriptor>;
  };
};
export type Conformer = RecordBase & {
  molecule_version_id: string;
  protein_id?: string | null;
  object_key: string;
  method: string;
  energy: number | null;
  energy_unit: string | null;
  seed: number | null;
  is_docking_pose: boolean;
};
export type Molecule = RecordBase & {
  registry_id: string;
  name: string;
  smiles: string | null;
  inchikey: string | null;
  formula: string | null;
  molecular_weight: number | null;
  scaffold: string | null;
  tags: string[];
  collections: string[];
  current_version: number;
  status: string;
  source_url: string | null;
  pubchem_cid: number | null;
  descriptors: Record<string, Descriptor>;
  svg_key?: string | null;
  similarity?: number | null;
  versions?: MoleculeVersion[];
  conformers?: Conformer[];
  predictions?: Prediction[];
  assays?: Assay[];
  provenance?: Provenance | null;
};
export type Protein = RecordBase & {
  target_id: string;
  pdb_id: string | null;
  name: string;
  object_key: string | null;
  resolution: number | null;
  chain_ids: string[];
  atom_count: number | null;
  status: string;
};
export type Pocket = RecordBase & {
  protein_id: string;
  name: string;
  residues: {
    chain: string;
    resi: number;
  }[];
  center: number[] | null;
  method: string;
  confidence: number | null;
};
export type Target = RecordBase & {
  sequences?: { id: string; label: string; length: number; object_key: string; validation_status: string }[];
  name: string;
  symbol: string;
  family: string;
  organism: string;
  uniprot_id: string | null;
  version: string;
  description: string;
  mutations: string[];
  evidence: Record<string, unknown>[];
  confidence: string;
  proteins: Protein[];
  pockets?: Pocket[];
  assays?: Assay[];
  provenance?: Provenance | null;
};
export type Prediction = RecordBase & {
  molecule_id: string;
  molecule_version_id: string;
  target_id: string | null;
  model_version_id: string | null;
  job_id: string | null;
  property: string;
  value: number | null;
  unit: string;
  confidence: number | null;
  uncertainty: number | null;
  uncertainty_method: string | null;
  model_name: string;
  model_version: string;
  dataset_source: string;
  dataset_version: string;
  ood_status: string;
  calibration_status: string;
  model_disagreement: number | null;
  recommended_action: string;
  explanation: string;
  status: string;
};
export type Assay = RecordBase & {
  molecule_id: string;
  molecule_version_id: string;
  target_id: string | null;
  assay_type: string;
  property: string;
  value: number | null;
  unit: string;
  relation: string;
  source_id: string;
  conditions: Record<string, unknown>;
};
export type Capability = {
  service: string;
  name: string;
  status: IntegrationStatus;
  engine: string | null;
  version: string | null;
  properties: string[];
  description: string;
  limitation: string;
  setup: string;
};
export type CapabilitiesResponse = PageResult<Capability> & {
  environment: string;
  rdkit_available: boolean;
  prediction_notice: string;
  generated_notice: string;
};
export type Dataset = RecordBase & {
  name: string;
  version: string;
  source_url: string;
  license: string;
  record_count: number | null;
  status: string;
  content_hash: string | null;
};
export type ModelVersion = RecordBase & {
  model_id: string;
  version: string;
  dataset_id: string | null;
  validation: Record<string, unknown>;
  calibration: Record<string, unknown>;
  applicability: Record<string, unknown>;
  runtime_seconds: number | null;
  cost_usd: number | null;
  deployment_status: string;
  drift: Record<string, unknown>;
};
export type ScientificModel = RecordBase & {
  name: string;
  family: string;
  supported_properties: string[];
  service: string;
  status: IntegrationStatus;
  description: string;
  capability: Capability | null;
  versions: ModelVersion[];
};
export type Job = RecordBase & {
  kind: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled" | "retrying";
  input: {
    molecule_id?: string | null;
    molecule_version_id?: string | null;
    target_id?: string | null;
    reaction_id?: string | null;
    parameters?: Record<string, unknown>;
  };
  output: {
    status: string;
    service?: string;
    message: string;
    data?: Record<string, unknown>;
    predictions?: Prediction[];
    limitations?: string[];
  } | null;
  error: string | null;
  progress: number;
  attempts: number;
  max_attempts: number;
  cancel_requested: boolean;
  started_at: string | null;
  completed_at: string | null;
};
export type RoutingModel = {
  origin?: "trained_local_baseline" | "deterministic_calculation" | "external_adapter";
  model_id: string;
  model_version_id: string;
  name: string;
  version: string;
  service: string;
  compatible: boolean;
  reasons: string[];
  runtime_seconds: number | null;
  cost_usd: number | null;
  validation: Record<string, unknown>;
  calibration: Record<string, unknown>;
  applicability: Record<string, unknown>;
  uncertainty: number | null;
  disagreement: number | null;
};
export type RoutingDecision = RecordBase & {
  molecule_id: string;
  target_id: string | null;
  property: string;
  selected_model_version_id: string | null;
  evidence: {
    profile: Record<string, unknown>;
    target: {
      symbol: string;
      version: string;
      family: string;
    } | null;
    candidates: RoutingModel[];
    selected: RoutingModel | null;
    alternatives: RoutingModel[];
    model_disagreement: number | null;
    uncertainty: number | null;
    selection_policy: string;
  };
  explanation: string;
  override_reason: string | null;
  overridden_by: string | null;
};
export type Candidate = RecordBase & {
  molecule_id: string;
  molecule_version_id: string;
  category: string;
  status: string;
  scientific_reason: string;
  rank: number | null;
  scores: Record<string, unknown>;
  approved_by: string | null;
  molecule: Molecule;
  version: MoleculeVersion;
  predictions: Prediction[];
  assays?: Assay[];
};
export type Approval = RecordBase & {
  resource_type: string;
  resource_id: string;
  decision: string;
  reason: string;
  reviewer_id: string;
  signature: string;
};
export type ExperimentResult = RecordBase & {
  experiment_id: string;
  replicate: number;
  value: number;
  unit: string;
  quality_status: string;
  instrument_key: string | null;
  notes: string;
  submitted_by: string;
};
export type Experiment = RecordBase & {
  experiment_id: string;
  name: string;
  molecule_id: string;
  molecule_version_id: string;
  target_id: string | null;
  prediction_id: string | null;
  candidate_id: string | null;
  property: string;
  unit: string;
  scientific_reason: string;
  expected_information_gain: number | null;
  cost_usd: number | null;
  duration_hours: number | null;
  risk: string;
  protocol: string;
  status: string;
  proposed_by: string;
  molecule: Molecule;
  prediction: Prediction | null;
  results: ExperimentResult[];
  approvals: Approval[];
};
export type Reaction = RecordBase & {
  name: string;
  reactants: string[];
  products: string[];
  catalysts: string[];
  solvent: string | null;
  temperature_c: number | null;
  pressure_bar: number | null;
  duration_hours: number | null;
  conditions: Record<string, unknown>;
  evidence: Record<string, unknown>;
  status: string;
  reviewed_by: string | null;
  routes: {
    id: string;
    steps: Record<string, unknown>[];
    starting_materials: Record<string, unknown>[];
    confidence: number | null;
    cost_usd: number | null;
    status: string;
  }[];
};
export type Feedback = RecordBase & {
  experiment_id: string;
  result_id: string;
  prediction_id: string | null;
  error: number | null;
  unit: string;
  status: string;
  action: string;
  experiment: Experiment;
  result: ExperimentResult;
  prediction: Prediction | null;
};
export type Report = RecordBase & {
  name: string;
  format: string;
  content_hash: string;
  object_key: string | null;
  created_by: string;
};
export type AuditEvent = RecordBase & {
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  previous_hash: string | null;
  event_hash: string;
};
export type Notification = RecordBase & {
  user_id: string | null;
  title: string;
  message: string;
  href: string;
  read: boolean;
};
export type ScientificPoint = {
  id: string;
  name: string;
  molecular_weight?: number | null;
  logp?: number | null;
  tpsa?: number | null;
  [key: string]: string | number | null | undefined;
};
export type Dashboard = {
  projects: Project[];
  counts: Record<string, number>;
  next_decision: {
    title: string;
    reason: string;
    href: string;
    action: string;
  };
  candidate_alerts: Candidate[];
  uncertainty_alerts: {
    prediction_id: string;
    property: string;
    reason: string;
  }[];
  model_health: Capability[];
  experiment_approvals: Experiment[];
  jobs: Job[];
  chemical_space: ScientificPoint[];
  active_learning: {
    status: string;
    recommendations: Record<string, unknown>[];
  };
  learning_loop: {
    observations: number;
    status: string;
  };
  activity: AuditEvent[];
};
export type Atom = {
  index?: number;
  serial?: number;
  element: string;
  name?: string;
  residue?: string;
  chain?: string;
  resi?: number;
  x: number;
  y: number;
  z: number;
};
export type StructureResponse = {
  status: string;
  message?: string;
  format?: string;
  content?: string;
  smiles?: string | null;
  coordinates?: {
    atoms: Atom[];
    bonds?: {
      start: number;
      end: number;
      order: number;
    }[];
    atom_count: number;
    bond_count?: number;
    dimension?: string;
    chain_ids?: string[];
  };
  method?: string;
  is_docking_pose?: boolean;
  version?: number;
  protein?: Protein;
  summary?: { residue_count: number; missing_residues_reported: string[]; alternate_location_count: number;
    ligands: { chain: string; residue_number: number; insertion: string; name: string; heavy_atoms: number }[] };
  svg_key?: string | null;
  protein_id?: string | null;
  coordinate_sha256?: string;
};
export type AtomOverlay = {
  kind: "uncertainty" | "model_disagreement";
  values: Record<string, number>;
  unit: string;
  method: string;
  coordinate_sha256: string;
  job_id: string;
  validation_status: string;
};
export type ContactAnnotation = {
  kind: "hydrogen_bond" | "hydrophobic_contact";
  start: Atom;
  end: Atom;
  distance: number;
  angle?: number;
  method: string;
  coordinate_sha256: string;
  job_id: string;
  validation_status: string;
};
export type GraphicsEvidence = {
  status: string;
  overlays: AtomOverlay[];
  interactions: ContactAnnotation[];
  message: string;
};
export type Governance = {
  organisation: {
    id: string;
    name: string;
    retention_days: number;
  };
  roles: Record<string, string[]>;
  audit_events: AuditEvent[];
  approvals: Approval[];
  policies: Record<string, string | number>;
  infrastructure: Record<string, string>;
};
