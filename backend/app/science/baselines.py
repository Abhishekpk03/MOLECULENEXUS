import hashlib
import json
import math
from datetime import datetime, timezone
from statistics import mean
from typing import Literal

import numpy as np
from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import select

from ..models import Dataset, DatasetArtifact, ModelVersion, Project, ScientificModel, TargetSequence
from ..repository import provenance
from ..schemas import StrictSchema
from ..security import audit, resource
from ..storage import storage
from .chemistry import RDKIT_AVAILABLE, RDKIT_STATUS, feature_version, morgan_bits, profile_smiles, tanimoto, wasm_calculate
from .contracts import MolecularInput, ScientificPrediction, ServiceOutput


METHOD_VERSION = "nexus-regression-2"
FEATURES = ("molecular_weight", "logp", "tpsa", "hbd", "hba", "rotatable_bonds", "heavy_atoms", "rings", "fraction_csp3")
FOLD_BITS = 256
METHODS = {
    "ridge": "Descriptor ridge regression",
    "morgan_knn": "Morgan fingerprint k-nearest neighbours",
    "morgan_ridge": "Morgan substructure ridge regression",
    "neural_mlp": "Descriptor + Morgan neural MLP",
}
CLASSIFICATION_METHODS = {
    "logistic_ridge": "Descriptor logistic regression",
    "morgan_logistic": "Morgan substructure logistic regression",
    "morgan_knn_clf": "Morgan fingerprint k-NN classifier",
    "neural_mlp_clf": "Descriptor + Morgan neural classifier",
}
ALL_METHODS = {**METHODS, **CLASSIFICATION_METHODS}
PARTITION_MINIMUM = {"train": 10, "validation": 3, "calibration": 9, "test": 3}
AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"


def protein_sequence_features(sequence: str) -> list[float]:
    """Compute 24 deterministic composition & physicochemical features for any protein sequence."""
    seq = "".join(ch for ch in sequence.upper() if ch in AMINO_ACIDS)
    n = max(len(seq), 1)
    freqs = [seq.count(aa) / n for aa in AMINO_ACIDS]
    hydrophobic = sum(seq.count(aa) for aa in "AILMFWV") / n
    aromatic = sum(seq.count(aa) for aa in "FWY") / n
    charged = sum(seq.count(aa) for aa in "DEKRH") / n
    length_norm = min(len(sequence) / 1500.0, 2.0)
    return [*freqs, hydrophobic, aromatic, charged, length_norm]


class QualificationCriteria(StrictSchema):
    max_test_rmse: float | None = Field(default=1.25, gt=0)
    max_test_mae: float | None = Field(default=1.0, gt=0)
    min_test_r2: float | None = Field(default=0.35, ge=-1.0, le=1.0)
    min_test_roc_auc: float | None = Field(default=0.65, ge=0.0, le=1.0)
    min_test_f1: float | None = Field(default=0.45, ge=0.0, le=1.0)
    max_brier_score: float | None = Field(default=0.25, gt=0.0, le=1.0)
    min_interval_coverage: float | None = Field(default=0.80, ge=0.0, le=1.0)
    min_test_n: int = Field(default=3, ge=1)


class TrainParameters(StrictSchema):
    dataset_id: str
    service: Literal["activity", "binding", "selectivity", "admet", "toxicity", "solubility", "permeability", "stability"]
    property: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=64)
    task_type: Literal["auto", "regression", "classification"] = "auto"
    qualification: QualificationCriteria | None = None


def qualify_metrics(scores: dict, criteria: QualificationCriteria | None = None, *, task_type: str = "regression") -> dict:
    """Evaluate held-out test metrics against pre-set scientific qualification thresholds."""
    rules = criteria or QualificationCriteria()
    test = scores.get("test") or {}
    checks = []
    n_test = test.get("n", 0)
    checks.append({"metric": "test_n", "actual": n_test, "threshold": f">= {rules.min_test_n}", "passed": n_test >= rules.min_test_n})
    if task_type == "classification":
        if rules.min_test_roc_auc is not None:
            auc = test.get("roc_auc")
            checks.append({"metric": "test_roc_auc", "actual": auc, "threshold": f">= {rules.min_test_roc_auc}",
                           "passed": isinstance(auc, (int, float)) and auc >= rules.min_test_roc_auc})
        if rules.min_test_f1 is not None:
            f1 = test.get("f1")
            checks.append({"metric": "test_f1", "actual": f1, "threshold": f">= {rules.min_test_f1}",
                           "passed": isinstance(f1, (int, float)) and f1 >= rules.min_test_f1})
        if rules.max_brier_score is not None:
            brier = test.get("brier_score")
            checks.append({"metric": "test_brier_score", "actual": brier, "threshold": f"<= {rules.max_brier_score}",
                           "passed": isinstance(brier, (int, float)) and brier <= rules.max_brier_score})
    else:
        if rules.max_test_rmse is not None:
            rmse = test.get("rmse")
            checks.append({"metric": "test_rmse", "actual": rmse, "threshold": f"<= {rules.max_test_rmse}",
                           "passed": isinstance(rmse, (int, float)) and rmse <= rules.max_test_rmse})
        if rules.max_test_mae is not None:
            mae = test.get("mae")
            checks.append({"metric": "test_mae", "actual": mae, "threshold": f"<= {rules.max_test_mae}",
                           "passed": isinstance(mae, (int, float)) and mae <= rules.max_test_mae})
        if rules.min_test_r2 is not None:
            r2 = test.get("r2")
            checks.append({"metric": "test_r2", "actual": r2, "threshold": f">= {rules.min_test_r2}",
                           "passed": isinstance(r2, (int, float)) and r2 >= rules.min_test_r2})
    if rules.min_interval_coverage is not None:
        cov = test.get("interval_coverage")
        checks.append({"metric": "interval_coverage", "actual": cov, "threshold": f">= {rules.min_interval_coverage}",
                       "passed": isinstance(cov, (int, float)) and cov >= rules.min_interval_coverage})
    passed = all(item["passed"] for item in checks)
    return {
        "passed": passed,
        "task_type": task_type,
        "criteria": rules.model_dump(),
        "checks": checks,
        "summary": "Passed automated held-out qualification thresholds; ready for scientific review."
        if passed else "Did not meet one or more held-out qualification thresholds.",
    }


def feature_row(smiles: str) -> dict:
    if RDKIT_AVAILABLE:
        profile, on_bits = profile_smiles(smiles), morgan_bits(smiles)
    else:
        result = wasm_calculate(smiles, fingerprint=True)
        profile, on_bits = result["profile"], result["on_bits"]
    bits = sum(1 << bit for bit in on_bits)
    return {"x": [profile["descriptors"][name]["value"] for name in FEATURES], "fp": format(bits, "x")}


def fit_ridge(train: list[dict]) -> dict:
    centers = [mean(row["x"][index] for row in train) for index in range(len(FEATURES))]
    scales = [math.sqrt(mean((row["x"][index] - center) ** 2 for row in train)) or 1.0 for index, center in enumerate(centers)]
    rows = [[1.0, *((value - center) / scale for value, center, scale in zip(row["x"], centers, scales))] for row in train]
    size = len(FEATURES) + 1
    matrix = [[sum(row[i] * row[j] for row in rows) + (1.0 if i == j and i else 0.0) for j in range(size)]
              + [sum(row[i] * observed["y"] for row, observed in zip(rows, train))] for i in range(size)]
    for index in range(size):
        pivot = max(range(index, size), key=lambda row: abs(matrix[row][index]))
        matrix[index], matrix[pivot] = matrix[pivot], matrix[index]
        divisor = matrix[index][index]
        matrix[index] = [value / divisor for value in matrix[index]]
        for row in range(size):
            if row != index:
                multiplier = matrix[row][index]
                matrix[row] = [value - multiplier * other for value, other in zip(matrix[row], matrix[index])]
    return {"coefficients": [row[-1] for row in matrix], "centers": centers, "scales": scales}


def fold_fingerprint(fp_hex: str, bits: int = FOLD_BITS) -> list[float]:
    fp = int(fp_hex, 16)
    vec = [0.0] * bits
    while fp:
        lsb = fp & -fp
        bit = lsb.bit_length() - 1
        vec[bit % bits] = 1.0
        fp ^= lsb
    return vec


def combined_vector(row: dict, centers: list[float], scales: list[float]) -> np.ndarray:
    desc = [(value - center) / scale for value, center, scale in zip(row["x"], centers, scales)]
    return np.asarray(desc + fold_fingerprint(row["fp"]), dtype=np.float64)


def fit_morgan_ridge(train: list[dict], alpha: float = 5.0) -> dict:
    centers = [mean(row["x"][index] for row in train) for index in range(len(FEATURES))]
    scales = [math.sqrt(mean((row["x"][index] - center) ** 2 for row in train)) or 1.0 for index, center in enumerate(centers)]
    X = np.vstack([combined_vector(row, centers, scales) for row in train])
    X_aug = np.hstack([np.ones((len(train), 1), dtype=np.float64), X])
    y = np.asarray([row["y"] for row in train], dtype=np.float64)
    reg = np.eye(X_aug.shape[1], dtype=np.float64) * alpha
    reg[0, 0] = 0.0
    weights = np.linalg.solve(X_aug.T @ X_aug + reg, X_aug.T @ y)
    return {"weights": weights.tolist(), "centers": centers, "scales": scales}


def fit_neural_mlp(train: list[dict], validation: list[dict], hidden: int = 32, epochs: int = 120, lr: float = 0.02) -> dict:
    centers = [mean(row["x"][index] for row in train) for index in range(len(FEATURES))]
    scales = [math.sqrt(mean((row["x"][index] - center) ** 2 for row in train)) or 1.0 for index, center in enumerate(centers)]
    X_tr = np.vstack([combined_vector(row, centers, scales) for row in train])
    y_tr = np.asarray([row["y"] for row in train], dtype=np.float64)
    X_va = np.vstack([combined_vector(row, centers, scales) for row in validation])
    y_va = np.asarray([row["y"] for row in validation], dtype=np.float64)
    rng = np.random.default_rng(42)
    in_dim = X_tr.shape[1]
    W1 = rng.normal(0.0, math.sqrt(2.0 / in_dim), size=(in_dim, hidden))
    b1 = np.zeros(hidden, dtype=np.float64)
    W2 = rng.normal(0.0, math.sqrt(1.0 / hidden), size=(hidden, 1))
    b2 = np.asarray([float(np.mean(y_tr))], dtype=np.float64)
    best_loss = float("inf")
    best_state = (W1.copy(), b1.copy(), W2.copy(), b2.copy())
    # Adam state
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    for step in range(1, epochs + 1):
        h_pre = X_tr @ W1 + b1
        h = np.maximum(0.0, h_pre)
        pred = (h @ W2 + b2).ravel()
        err = pred - y_tr
        n = len(y_tr)
        d_pred = (2.0 / n) * err[:, None]
        g_W2 = h.T @ d_pred + 1e-3 * W2
        g_b2 = d_pred.sum(axis=0)
        d_h = d_pred @ W2.T
        d_h[h_pre <= 0.0] = 0.0
        g_W1 = X_tr.T @ d_h + 1e-3 * W1
        g_b1 = d_h.sum(axis=0)
        grads = [g_W1, g_b1, g_W2, g_b2]
        for idx, (param, grad) in enumerate(zip(params, grads)):
            m[idx] = 0.9 * m[idx] + 0.1 * grad
            v[idx] = 0.999 * v[idx] + 0.001 * (grad * grad)
            m_hat = m[idx] / (1.0 - 0.9 ** step)
            v_hat = v[idx] / (1.0 - 0.999 ** step)
            param -= lr * m_hat / (np.sqrt(v_hat) + 1e-8)
        va_pred = (np.maximum(0.0, X_va @ W1 + b1) @ W2 + b2).ravel()
        va_loss = float(np.mean((va_pred - y_va) ** 2))
        if va_loss < best_loss:
            best_loss = va_loss
            best_state = (W1.copy(), b1.copy(), W2.copy(), b2.copy())
    W1_b, b1_b, W2_b, b2_b = best_state
    return {"w1": W1_b.tolist(), "b1": b1_b.tolist(), "w2": W2_b.ravel().tolist(), "b2": float(b2_b[0]),
            "centers": centers, "scales": scales}


def _sigmoid(z: np.ndarray | float):
    clipped = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def fit_logistic(train: list[dict], *, use_morgan: bool = False, alpha: float = 2.0, epochs: int = 180, lr: float = 0.08) -> dict:
    centers = [mean(row["x"][index] for row in train) for index in range(len(FEATURES))]
    scales = [math.sqrt(mean((row["x"][index] - center) ** 2 for row in train)) or 1.0 for index, center in enumerate(centers)]
    if use_morgan:
        X = np.vstack([combined_vector(row, centers, scales) for row in train])
    else:
        X = np.asarray([[(v - c) / s for v, c, s in zip(row["x"], centers, scales)] for row in train], dtype=np.float64)
    y = np.asarray([row["y"] for row in train], dtype=np.float64)
    pos = max(float(np.sum(y == 1.0)), 1.0)
    neg = max(float(np.sum(y == 0.0)), 1.0)
    sample_w = np.where(y == 1.0, len(y) / (2.0 * pos), len(y) / (2.0 * neg))
    w = np.zeros(X.shape[1], dtype=np.float64)
    b = float(math.log(pos / neg))
    m_w, v_w = np.zeros_like(w), np.zeros_like(w)
    m_b, v_b = 0.0, 0.0
    for step in range(1, epochs + 1):
        p = _sigmoid(X @ w + b)
        diff = ((p - y) * sample_w) / len(y)
        g_w = X.T @ diff + (alpha / len(y)) * w
        g_b = float(np.sum(diff))
        m_w = 0.9 * m_w + 0.1 * g_w
        v_w = 0.999 * v_w + 0.001 * (g_w * g_w)
        m_b = 0.9 * m_b + 0.1 * g_b
        v_b = 0.999 * v_b + 0.001 * (g_b * g_b)
        w -= lr * (m_w / (1.0 - 0.9 ** step)) / (np.sqrt(v_w / (1.0 - 0.999 ** step)) + 1e-8)
        b -= lr * (m_b / (1.0 - 0.9 ** step)) / (math.sqrt(v_b / (1.0 - 0.999 ** step)) + 1e-8)
    return {"weights": [b, *w.tolist()], "centers": centers, "scales": scales, "use_morgan": use_morgan}


def fit_neural_mlp_clf(train: list[dict], validation: list[dict], hidden: int = 32, epochs: int = 120, lr: float = 0.02) -> dict:
    centers = [mean(row["x"][index] for row in train) for index in range(len(FEATURES))]
    scales = [math.sqrt(mean((row["x"][index] - center) ** 2 for row in train)) or 1.0 for index, center in enumerate(centers)]
    X_tr = np.vstack([combined_vector(row, centers, scales) for row in train])
    y_tr = np.asarray([row["y"] for row in train], dtype=np.float64)
    X_va = np.vstack([combined_vector(row, centers, scales) for row in validation])
    y_va = np.asarray([row["y"] for row in validation], dtype=np.float64)
    rng = np.random.default_rng(42)
    in_dim = X_tr.shape[1]
    W1 = rng.normal(0.0, math.sqrt(2.0 / in_dim), size=(in_dim, hidden))
    b1 = np.zeros(hidden, dtype=np.float64)
    W2 = rng.normal(0.0, math.sqrt(1.0 / hidden), size=(hidden, 1))
    pos = max(float(np.sum(y_tr == 1.0)), 1.0)
    neg = max(float(np.sum(y_tr == 0.0)), 1.0)
    b2 = np.asarray([math.log(pos / neg)], dtype=np.float64)
    best_loss = float("inf")
    best_state = (W1.copy(), b1.copy(), W2.copy(), b2.copy())
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    for step in range(1, epochs + 1):
        h_pre = X_tr @ W1 + b1
        h = np.maximum(0.0, h_pre)
        p = _sigmoid((h @ W2 + b2).ravel())
        d_pred = ((p - y_tr) / len(y_tr))[:, None]
        g_W2 = h.T @ d_pred + 1e-3 * W2
        g_b2 = d_pred.sum(axis=0)
        d_h = d_pred @ W2.T
        d_h[h_pre <= 0.0] = 0.0
        g_W1 = X_tr.T @ d_h + 1e-3 * W1
        g_b1 = d_h.sum(axis=0)
        for idx, (param, grad) in enumerate(zip(params, [g_W1, g_b1, g_W2, g_b2])):
            m[idx] = 0.9 * m[idx] + 0.1 * grad
            v[idx] = 0.999 * v[idx] + 0.001 * (grad * grad)
            param -= lr * (m[idx] / (1.0 - 0.9 ** step)) / (np.sqrt(v[idx] / (1.0 - 0.999 ** step)) + 1e-8)
        va_p = np.clip(_sigmoid((np.maximum(0.0, X_va @ W1 + b1) @ W2 + b2).ravel()), 1e-6, 1.0 - 1e-6)
        va_loss = float(-np.mean(y_va * np.log(va_p) + (1.0 - y_va) * np.log(1.0 - va_p)))
        if va_loss < best_loss:
            best_loss = va_loss
            best_state = (W1.copy(), b1.copy(), W2.copy(), b2.copy())
    W1_b, b1_b, W2_b, b2_b = best_state
    return {"w1": W1_b.tolist(), "b1": b1_b.tolist(), "w2": W2_b.ravel().tolist(), "b2": float(b2_b[0]),
            "centers": centers, "scales": scales}


def estimate(artifact: dict, query: dict) -> tuple[float, float]:
    query_fp = int(query["fp"], 16)
    matches = sorted(((tanimoto(query_fp, int(row["fp"], 16)), row["y"]) for row in artifact["train"]), reverse=True)
    score = matches[0][0]
    method = artifact["method"]
    if method in {"morgan_knn", "morgan_knn_clf"}:
        neighbors = matches[:5]
        weights = [max(.01, value) for value, _ in neighbors]
        return sum(weight * row[1] for weight, row in zip(weights, neighbors)) / sum(weights), score
    if method in {"morgan_ridge", "morgan_logistic"}:
        vec = combined_vector(query, artifact["centers"], artifact["scales"])
        w = np.asarray(artifact["weights"], dtype=np.float64)
        logit = float(w[0] + vec @ w[1:])
        return (float(_sigmoid(logit)), score) if method == "morgan_logistic" else (logit, score)
    if method == "logistic_ridge":
        x = np.asarray([(v - c) / s for v, c, s in zip(query["x"], artifact["centers"], artifact["scales"])], dtype=np.float64)
        w = np.asarray(artifact["weights"], dtype=np.float64)
        return float(_sigmoid(float(w[0] + x @ w[1:]))), score
    if method in {"neural_mlp", "neural_mlp_clf"}:
        vec = combined_vector(query, artifact["centers"], artifact["scales"])
        W1 = np.asarray(artifact["w1"], dtype=np.float64)
        b1 = np.asarray(artifact["b1"], dtype=np.float64)
        W2 = np.asarray(artifact["w2"], dtype=np.float64)
        raw = float(np.maximum(0.0, vec @ W1 + b1) @ W2 + artifact["b2"])
        return (float(_sigmoid(raw)), score) if method == "neural_mlp_clf" else (raw, score)
    features = [1.0, *((value - center) / scale for value, center, scale in zip(query["x"], artifact["centers"], artifact["scales"]))]
    return sum(coefficient * value for coefficient, value in zip(artifact["coefficients"], features)), score


def roc_auc_score(y_true: list[float], y_prob: list[float]) -> float | None:
    pos = [p for y, p in zip(y_true, y_prob) if y >= 0.5]
    neg = [p for y, p in zip(y_true, y_prob) if y < 0.5]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def pr_auc_score(y_true: list[float], y_prob: list[float]) -> float | None:
    total_pos = sum(1 for y in y_true if y >= 0.5)
    if total_pos == 0:
        return None
    ranked = sorted(zip(y_prob, y_true), reverse=True)
    tp = 0
    precisions = []
    for idx, (_, y) in enumerate(ranked, start=1):
        if y >= 0.5:
            tp += 1
            precisions.append(tp / idx)
    return sum(precisions) / total_pos


def classification_metrics(artifact: dict, records: list[dict], half_width: float) -> dict:
    y_true = [row["y"] for row in records]
    y_prob = [estimate(artifact, row)[0] for row in records]
    tp = sum(1 for y, p in zip(y_true, y_prob) if y >= 0.5 and p >= 0.5)
    fp = sum(1 for y, p in zip(y_true, y_prob) if y < 0.5 and p >= 0.5)
    tn = sum(1 for y, p in zip(y_true, y_prob) if y < 0.5 and p < 0.5)
    fn = sum(1 for y, p in zip(y_true, y_prob) if y >= 0.5 and p < 0.5)
    n = len(records)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    brier = mean((p - y) ** 2 for y, p in zip(y_true, y_prob))
    return {
        "n": n,
        "accuracy": (tp + tn) / n,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "roc_auc": roc_auc_score(y_true, y_prob),
        "pr_auc": pr_auc_score(y_true, y_prob),
        "brier_score": brier,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "interval_coverage": mean(abs(y - p) <= half_width for y, p in zip(y_true, y_prob)),
    }


def feature_attributions(artifact: dict, query: dict) -> list[dict]:
    """Return top physicochemical descriptor contributions for linear/logistic models."""
    method = artifact["method"]
    if method == "ridge":
        weights = artifact["coefficients"][1:]
    elif method in {"morgan_ridge", "logistic_ridge", "morgan_logistic"}:
        weights = artifact["weights"][1:1 + len(FEATURES)]
    else:
        return []
    contribs = []
    for name, w, val, c, s in zip(FEATURES, weights, query["x"], artifact["centers"], artifact["scales"]):
        effect = float(w) * ((val - c) / s)
        contribs.append({"feature": name, "contribution": round(effect, 4), "direction": "increases" if effect >= 0 else "decreases"})
    return sorted(contribs, key=lambda item: abs(item["contribution"]), reverse=True)[:5]


def metrics(artifact: dict, records: list[dict], half_width: float) -> dict:
    comparisons = [(row["y"], estimate(artifact, row)[0]) for row in records]
    errors = [abs(measured - predicted) for measured, predicted in comparisons]
    average = mean(row["y"] for row in records)
    total = sum((row["y"] - average) ** 2 for row in records)
    squared = sum(error * error for error in errors)
    return {"n": len(errors), "mae": mean(errors), "rmse": math.sqrt(squared / len(errors)),
            "r2": 1 - squared / total if total > 0 and math.isfinite(squared / total) else None,
            "interval_coverage": mean(error <= half_width for error in errors)}


def fit(method: str, partitions: dict[str, list[dict]]) -> tuple[dict, dict]:
    train = partitions["train"]
    task_type = "classification" if method in CLASSIFICATION_METHODS else "regression"
    artifact = {"method": method, "task_type": task_type, "version": METHOD_VERSION,
                "rdkit": feature_version(), "train": [{"fp": row["fp"], "y": row["y"]} for row in train]}
    if method == "ridge":
        artifact.update(fit_ridge(train))
    elif method == "morgan_ridge":
        artifact.update(fit_morgan_ridge(train))
    elif method == "neural_mlp":
        artifact.update(fit_neural_mlp(train, partitions["validation"]))
    elif method == "logistic_ridge":
        artifact.update(fit_logistic(train, use_morgan=False))
    elif method == "morgan_logistic":
        artifact.update(fit_logistic(train, use_morgan=True))
    elif method == "neural_mlp_clf":
        artifact.update(fit_neural_mlp_clf(train, partitions["validation"]))
    residuals = sorted(abs(row["y"] - estimate(artifact, row)[0]) for row in partitions["calibration"])
    rank = math.ceil((len(residuals) + 1) * .90)
    artifact["half_width"] = residuals[rank - 1]
    coverage_scores = sorted(estimate(artifact, row)[1] for row in partitions["validation"])
    artifact["similarity_floor"] = max(.2, coverage_scores[int(.05 * (len(coverage_scores) - 1))])
    scorer = classification_metrics if task_type == "classification" else metrics
    return artifact, {"validation": scorer(artifact, partitions["validation"], artifact["half_width"]),
                      "test": scorer(artifact, partitions["test"], artifact["half_width"])}


def training_data(records: list[dict], parameters: TrainParameters) -> dict:
    grouped = {partition: {} for partition in PARTITION_MINIMUM}
    for row in records:
        if row["property"] != parameters.property or row["unit"] != parameters.unit or row["split"] not in grouped:
            continue
        if row["evidence_kind"] not in {"published_experiment", "verified_experiment", "qc_accepted_laboratory"}:
            continue
        if abs(row["value"]) > 1e12:
            raise HTTPException(422, "This baseline supports finite endpoint values no larger than 10¹² in absolute magnitude.")
        grouped[row["split"]].setdefault(row["identity"], []).append(row)
    if any(len(grouped[partition]) < minimum for partition, minimum in PARTITION_MINIMUM.items()):
        counts = ", ".join(f"{partition} {len(grouped[partition])}/{minimum}" for partition, minimum in PARTITION_MINIMUM.items())
        raise HTTPException(422, f"This endpoint needs published or verified observations with enough distinct identities per partition. {counts}.")
    return {
        partition: [{**feature_row(rows[0]["smiles"]), "y": mean(row["value"] for row in rows)} for rows in identities.values()]
        for partition, identities in grouped.items()
    }


def can_train(db, user, project_id: str, parameters: TrainParameters, target_id: str | None):
    dataset = resource(db, Dataset, parameters.dataset_id, user)
    if dataset.project_id != project_id:
        raise HTTPException(422, "The dataset belongs to another project.")
    release = db.scalar(select(DatasetArtifact).where(DatasetArtifact.dataset_id == dataset.id))
    if not release or release.processing.get("target_id") != target_id:
        raise HTTPException(422, "Select a data release with the same target context as the training request.")
    if parameters.service in {"activity", "binding", "selectivity"} and not target_id:
        raise HTTPException(422, "Target-specific baselines require a dataset pinned to one target.")
    return dataset, release


def train_job(db, user, job) -> dict:
    parameters = TrainParameters.model_validate(job.input["parameters"])
    dataset, release = can_train(db, user, job.project_id, parameters, job.input.get("target_id"))
    if not feature_version():
        return {"status": "unavailable", "service": job.kind, "message": RDKIT_STATUS, "data": {}}
    if not release.split["training_ready"]:
        return {"status": "unavailable", "service": job.kind, "message": "Import a structurally validated release with eligible holdout partitions.", "data": {}}
    try:
        partitions = training_data(json.loads(storage.read(release.records_key)), parameters)
    except HTTPException as error:
        return {"status": "unavailable", "service": job.kind, "message": error.detail, "data": {}}
    comparison_key = hashlib.sha256(f"{release.records_key}|{parameters.service}|{parameters.property}|{parameters.unit}|{METHOD_VERSION}".encode()).hexdigest()
    target_id = job.input.get("target_id")
    target_seq = db.scalar(select(TargetSequence).where(TargetSequence.target_id == target_id)) if target_id else None
    protein_context = None
    if target_seq:
        fasta_raw = storage.read(target_seq.object_key).decode("utf-8", errors="ignore")
        seq_only = "".join(line.strip() for line in fasta_raw.splitlines() if not line.startswith(">"))
        protein_context = {
            "sequence_sha256": target_seq.content_hash,
            "sequence_length": target_seq.length,
            "protein_features": protein_sequence_features(seq_only),
        }
    all_y = [row["y"] for part in partitions.values() for row in part]
    train_y = {row["y"] for row in partitions["train"]}
    is_binary = bool(all_y) and all(y in (0.0, 1.0) for y in all_y) and {0.0, 1.0}.issubset(train_y)
    task_type = "classification" if (parameters.task_type == "classification" or (parameters.task_type == "auto" and is_binary)) else "regression"
    method_map = CLASSIFICATION_METHODS if task_type == "classification" else METHODS
    family_name = "Local classification baseline" if task_type == "classification" else "Local regression baseline"
    fitted = {method: fit(method, partitions) for method in method_map}
    db.refresh(db.get(Project, job.project_id), with_for_update=True)
    models = []
    for method, label in method_map.items():
        artifact, scores = fitted[method]
        qualification = qualify_metrics(scores, parameters.qualification, task_type=task_type)
        artifact.update(property=parameters.property, unit=parameters.unit, target_id=target_id,
                        protein_context=protein_context,
                        dataset_id=dataset.id, dataset_version=dataset.version, records_key=release.records_key)
        encoded = json.dumps(artifact, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
        stored = storage.put(db, user, encoded, f"{method}-baseline.json", job.project_id, "application/json")
        name = f"{label} · {parameters.property}"[:200]
        model = db.scalar(select(ScientificModel).where(ScientificModel.project_id == job.project_id,
                                                        ScientificModel.name == name, ScientificModel.service == parameters.service,
                                                        ScientificModel.family == family_name))
        number = stored.sha256[:20]
        model_source = provenance(db, user, job.project_id, dataset.source_url, dataset.id, "computationally_evaluated_baseline",
                                  model_version=number, dataset_version=dataset.version, content_hash=stored.sha256,
                                  details={"job_id": job.id, "method": method, "task_type": task_type,
                                           "comparison_key": comparison_key, "observation_release": release.id})
        if model is None:
            model = ScientificModel(organisation_id=user.organisation_id, project_id=job.project_id, name=name,
                                    family=family_name, supported_properties=[parameters.property], service=parameters.service,
                                    status="CONNECTED", validation_status="computationally_evaluated_baseline", provenance_id=model_source.id)
            db.add(model)
            db.flush()
        version = db.scalar(select(ModelVersion).where(ModelVersion.model_id == model.id, ModelVersion.version == number))
        if version is None:
            version = ModelVersion(organisation_id=user.organisation_id, project_id=job.project_id, model_id=model.id, version=number,
                                   dataset_id=dataset.id, deployment_status="connected", validation_status="computationally_evaluated_baseline",
                                   artifact_key=stored.key, provenance_id=model_source.id,
                                   validation={"kind": "trained_local_baseline", "task_type": task_type, "comparison_key": comparison_key, "metrics": scores,
                                               "qualification": qualification,
                                               "method": method, "split": release.split["method"], "unit": parameters.unit,
                                               "limitations": "Internal holdouts only. No independent scientific release review."},
                                   calibration={"status": "split_conformal", "nominal_coverage": .90, "half_width": artifact["half_width"]},
                                   applicability={"target_id": target_id,
                                                  "protein_sequence_sha256": protein_context["sequence_sha256"] if protein_context else None,
                                                  "minimum_morgan_similarity": artifact["similarity_floor"],
                                                  "required_features": ["verified_chemical_structure", "rdkit"]})
            db.add(version)
            db.flush()
            audit(db, user, "model.baseline_trained", "model_version", version.id, {"job_id": job.id, "dataset_id": dataset.id}, job.project_id)
        models.append({"model_version_id": version.id, "name": name, "version": number, "task_type": task_type, "metrics": scores, "qualification": qualification})
    return {"status": "completed", "service": job.kind, "message": f"{len(models)} local {task_type} baselines registered with disjoint holdout metrics.",
            "data": {"release_id": dataset.id, "task_type": task_type, "models": models, "comparison_key": comparison_key}}


def run_baseline(db, service: str, version: ModelVersion, input_data: MolecularInput) -> ServiceOutput:
    artifact = json.loads(storage.read(version.artifact_key))
    if not feature_version() or artifact["rdkit"] != feature_version() or artifact["version"] != METHOD_VERSION:
        return ServiceOutput(status="unavailable", service=service, message="The trained artifact requires its recorded RDKit and feature versions.")
    dataset = db.get(Dataset, version.dataset_id)
    model = db.get(ScientificModel, version.model_id)
    q_row = feature_row(input_data.smiles)
    value, score = estimate(artifact, q_row)
    attributions = feature_attributions(artifact, q_row)
    in_domain = score >= artifact["similarity_floor"]
    driver_note = (" Top drivers: " + ", ".join(f"{a['feature']} ({a['direction']})" for a in attributions[:2]) + ".") if attributions else ""
    return ServiceOutput(status="completed", service=service, message="Local baseline inference completed.",
                         data={"nearest_training_similarity": score, "artifact_version": artifact["version"],
                               "model_origin": "trained_local_baseline", "task_type": artifact.get("task_type", "regression"),
                               "feature_attributions": attributions},
                         predictions=[ScientificPrediction(
                             property=artifact["property"], value=value, unit=artifact["unit"],
                             confidence=value if artifact.get("task_type") == "classification" and in_domain else None,
                             uncertainty=artifact["half_width"] if in_domain else None,
                             uncertainty_method="split conformal 90% interval half-width" if in_domain else None,
                             model_name=model.name, model_version=version.version, dataset_source=dataset.source_url, dataset_version=dataset.version,
                             ood_status="in_domain" if in_domain else "out_of_domain", calibration_status="split_conformal" if in_domain else "unassessed",
                             timestamp=datetime.now(timezone.utc).isoformat(), recommended_action="Compare with compatible measured evidence.",
                             explanation=f"Prediction from a versioned local {artifact.get('task_type', 'regression')} artifact. Applicability uses nearest training Morgan similarity.{driver_note}",
                             status="completed", validation_status="computational_prediction")])
