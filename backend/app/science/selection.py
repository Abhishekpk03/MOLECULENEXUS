import math


def pareto_front(points: list[dict], objectives: dict[str, str]) -> list[str]:
    """Return non-dominated complete rows for minimization/maximization objectives."""
    complete = [point for point in points if all(point.get(name) is not None and math.isfinite(float(point[name])) for name in objectives)]
    selected = []
    for point in complete:
        dominated = False
        for other in complete:
            if other["id"] == point["id"]:
                continue
            comparisons = [(other[name] >= point[name], other[name] > point[name]) if direction == "maximize" else (other[name] <= point[name], other[name] < point[name]) for name, direction in objectives.items()]
            if all(comparison[0] for comparison in comparisons) and any(comparison[1] for comparison in comparisons):
                dominated = True
                break
        if not dominated:
            selected.append(point["id"])
    return selected


def hard_filter(point: dict, constraints: dict) -> tuple[bool, list[str]]:
    reasons = []
    for name, limits in constraints.items():
        value = point.get(name)
        if value is None:
            reasons.append(f"{name} evidence is missing")
            continue
        if "min" in limits and value < limits["min"]:
            reasons.append(f"{name} is below the required minimum")
        if "max" in limits and value > limits["max"]:
            reasons.append(f"{name} exceeds the required maximum")
    return not reasons, reasons


def information_gain(uncertainty: float | None, noise_variance: float | None, calibrated: bool) -> float | None:
    """Gaussian observation entropy reduction, in nats, with stated noise variance."""
    if not calibrated or uncertainty is None or noise_variance is None or uncertainty < 0 or noise_variance <= 0:
        return None
    return 0.5 * math.log1p(uncertainty ** 2 / noise_variance)


def compare_observation(predicted: float | None, observed: float, predicted_unit: str | None, observed_unit: str, quality_status: str) -> dict:
    if quality_status != "accepted":
        return {"error": None, "status": "awaiting_qc", "reason": "Accept quality control before comparing measurements."}
    if predicted is None:
        return {"error": None, "status": "missing_prediction", "reason": "No compatible numeric prediction is available."}
    if predicted_unit != observed_unit:
        return {"error": None, "status": "incompatible_units", "reason": "Explicit unit harmonization is required."}
    return {"error": observed - predicted, "absolute_error": abs(observed - predicted), "status": "comparable", "reason": "Observed minus predicted in the same unit."}
