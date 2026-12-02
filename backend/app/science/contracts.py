from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class IntegrationStatus(str, Enum):
    CONNECTED = "CONNECTED"
    SIMULATED = "SIMULATED FOR DEVELOPMENT"
    CREDENTIALS = "AWAITING CREDENTIALS"
    VALIDATION = "AWAITING SCIENTIFIC VALIDATION"
    BLOCKED = "BLOCKED"
    FUTURE = "FUTURE SCOPE"


class Capability(BaseModel):
    service: str
    name: str
    status: IntegrationStatus
    engine: str | None = None
    version: str | None = None
    properties: list[str]
    description: str
    limitation: str
    setup: str


class ScientificPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    property: str
    value: float | None
    unit: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty: float | None = Field(default=None, ge=0)
    uncertainty_method: str | None = None
    model_name: str
    model_version: str
    dataset_source: str
    dataset_version: str
    ood_status: str
    calibration_status: str
    model_disagreement: float | None = Field(default=None, ge=0)
    timestamp: str
    recommended_action: str
    explanation: str
    status: str
    validation_status: str


class ServiceOutput(BaseModel):
    status: str
    service: str
    message: str
    predictions: list[ScientificPrediction] = Field(default_factory=list)
    data: dict = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)


class MolecularInput(BaseModel):
    smiles: str | None
    molecule_id: str
    molecule_version: int
    target_id: str | None = None
    target_version: str | None = None
    parameters: dict = Field(default_factory=dict)
