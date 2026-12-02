import json
import math
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..schemas import StrictSchema
from .chemistry import RDKIT_AVAILABLE, profile_smiles, require_rdkit, wasm_calculate


TRANSFORMS = json.loads(Path(__file__).with_name("reaction_templates.json").read_text(encoding="utf-8"))


class TransformParameters(StrictSchema):
    template: Literal["ester_hydrolysis", "ketone_reduction", "aldehyde_oxidation", "primary_alcohol_oxidation"]


class ResponseParameters(StrictSchema):
    dose_mg: float = Field(gt=0, le=1e7)
    volume_l: float = Field(gt=0, le=1e6)
    clearance_l_h: float = Field(gt=0, le=1e6)
    ec50_mg_l: float = Field(gt=0, le=1e6)
    max_effect_pct: float = Field(gt=0, le=100)
    duration_h: float = Field(gt=0, le=720)


def transform(smiles: str, parameters: TransformParameters) -> dict:
    if not RDKIT_AVAILABLE:
        result = wasm_calculate(smiles, template=parameters.template)
        output = transformation_result(parameters.template, result["profile"], result["products"], result["rejected"])
        output["limitations"].append("The WASM runtime does not expose mapped product atom provenance.")
        return output
    require_rdkit()
    from rdkit import Chem, rdBase
    from rdkit.Chem import rdChemReactions

    _, smarts = TRANSFORMS[parameters.template]
    reactant_profile = profile_smiles(smiles)
    reactant = Chem.MolFromSmiles(reactant_profile["smiles"])
    rule = rdChemReactions.ReactionFromSmarts(smarts)
    products = {}
    rejected = 0
    for outcome in rule.RunReactants((reactant,), maxProducts=32):
        variants = []
        for product in outcome:
            try:
                with rdBase.BlockLogs():
                    Chem.SanitizeMol(product)
                Chem.AssignStereochemistry(product, cleanIt=True, force=True)
                canonical = Chem.MolToSmiles(product, isomericSmiles=True)
                # Store atom provenance against the SMILES atom order rather than the transient RDKit object.
                order = [int(index) for index in product.GetProp("_smilesAtomOutputOrder").strip("[],").split(",") if index.strip()]
                mapping = []
                for output_index, original_index in enumerate(order, start=1):
                    atom = product.GetAtomWithIdx(original_index)
                    if atom.HasProp("react_atom_idx"):
                        mapping.append({"product_atom": output_index, "reactant_atom": atom.GetIntProp("react_atom_idx") + 1})
                if canonical != reactant_profile["smiles"]:
                    variants.append((canonical, mapping))
            except (ValueError, RuntimeError, KeyError):
                break
        else:
            for canonical, mapping in variants:
                if canonical not in products:
                    profile = profile_smiles(canonical)
                    products[canonical] = {"smiles": canonical, "profile": profile, "atom_mapping": mapping}
            continue
        rejected += 1
    return transformation_result(parameters.template, reactant_profile, list(products.values()), rejected)


def transformation_result(template: str, reactant_profile: dict, products: list[dict], rejected: int) -> dict:
    return {
        "status": "completed" if products else "unavailable", "service": "structure_transform",
        "message": "Sanitized product structures derived." if products else "This template produced no valid structure for the selected reactant.",
        "predictions": [], "data": {"template": template, "name": TRANSFORMS[template][0], "software": reactant_profile["engine"],
                                    "method": "Mapped reaction SMARTS", "template_version": "1", "reactant": reactant_profile,
                                    "products": products, "invalid_outcomes": rejected, "evidence_kind": "simulation"},
        "limitations": ["Template outcomes are virtual structures. Conditions, yield, selectivity and feasibility have no experimental evidence here.",
                        "Unspecified stereochemistry requires separate review."],
    }


def response_curve(parameters: ResponseParameters) -> dict:
    initial = parameters.dose_mg / parameters.volume_l
    rate = parameters.clearance_l_h / parameters.volume_l
    if not math.isfinite(initial) or not math.isfinite(rate) or rate <= 0 or initial > 1e9 or rate > 1e6:
        raise ValueError("The dose, clearance and volume imply a simulation outside the numeric range.")
    exposure = parameters.dose_mg / parameters.clearance_l_h
    half_life = math.log(2) / rate
    if not math.isfinite(exposure) or not math.isfinite(half_life):
        raise ValueError("The supplied parameters imply unbounded exposure or half-life.")
    points = []
    for index in range(61):
        time = parameters.duration_h * index / 60
        concentration = initial * math.exp(-rate * time)
        effect = parameters.max_effect_pct * (concentration / (parameters.ec50_mg_l + concentration))
        points.append({"time_h": time, "concentration_mg_l": concentration, "effect_pct": effect})
    return {
        "status": "completed", "service": "response_simulation", "message": "Concentration-time and response curves calculated.",
        "predictions": [], "data": {"method": "Single IV bolus, one compartment, first-order elimination and direct Emax",
                                    "version": "nexus-pkpd-1", "evidence_kind": "simulation", "parameters": parameters.model_dump(),
                                    "half_life_h": half_life, "model_auc_0_infinity_mg_h_l": exposure, "points": points},
        "limitations": ["This is a mathematical simulation using declared inputs. It does not estimate a molecule's parameters or recommend a dose.",
                        "Assumes instantaneous distribution, linear clearance and direct equilibrium effect."],
    }
