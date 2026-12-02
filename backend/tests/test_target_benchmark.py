import io
import json

import httpx

from app.science.baselines import (
    FEATURES,
    QualificationCriteria,
    estimate,
    feature_attributions,
    fit,
    protein_sequence_features,
    qualify_metrics,
)
from app.science.chembl import curate_target_activities
from app.science.public_datasets import fetch_public_preset, list_public_presets
from app.science.router import order_eligible


def _mock_chembl_client():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/target.json" in url:
            return httpx.Response(200, json={
                "targets": [{
                    "target_chembl_id": "CHEMBL203",
                    "pref_name": "Epidermal growth factor receptor erbB1",
                    "target_components": [{"accession": "P00533"}],
                }]
            })
        if "/activity.json" in url:
            return httpx.Response(200, json={
                "activities": [
                    {
                        "activity_id": 1001,
                        "canonical_smiles": "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1",
                        "standard_type": "IC50",
                        "standard_relation": "=",
                        "pchembl_value": "8.45",
                        "document_chembl_id": "CHEMBL1140001",
                        "document_year": 2021,
                    },
                    {
                        "activity_id": 1002,
                        "canonical_smiles": "C#Cc1cccc(Nc2ncnc3cc(OCCOC)c(OCCOC)cc23)c1",
                        "standard_type": "IC50",
                        "standard_relation": ">",
                        "pchembl_value": "5.00",
                        "document_chembl_id": "CHEMBL1140002",
                        "document_year": 2020,
                    },
                    {
                        "activity_id": 1003,
                        "canonical_smiles": "CCO",
                        "standard_type": "IC50",
                        "standard_relation": "=",
                        "pchembl_value": "4.20",
                        "document_chembl_id": "CHEMBL1140003",
                        "document_year": 2022,
                    },
                ],
                "page_meta": {"next": None},
            })
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_curate_target_activities_filters_and_formats():
    with _mock_chembl_client() as client:
        csv_bytes, digest, meta = curate_target_activities(uniprot_id="P00533", client=client)
    assert len(digest) == 64
    assert meta["target_chembl_id"] == "CHEMBL203"
    assert meta["record_count"] == 2  # activity 1002 excluded because relation is '>'
    lines = csv_bytes.decode("utf-8").strip().splitlines()
    assert lines[0] == "smiles,property,value,unit,source_identifier,observed_on,evidence_kind"
    assert "chembl:1001:CHEMBL1140001,2021-01-01,published_experiment" in lines[1]


def test_qualify_metrics_pass_and_fail():
    passing = qualify_metrics({
        "test": {"n": 25, "rmse": 0.72, "mae": 0.55, "r2": 0.68, "interval_coverage": 0.92}
    })
    assert passing["passed"] is True
    assert all(check["passed"] for check in passing["checks"])

    failing = qualify_metrics(
        {"test": {"n": 10, "rmse": 1.65, "mae": 1.25, "r2": 0.10, "interval_coverage": 0.60}},
        QualificationCriteria(max_test_rmse=1.0, max_test_mae=0.8, min_test_r2=0.4, min_interval_coverage=0.85, min_test_n=5),
    )
    assert failing["passed"] is False
    assert any(not check["passed"] for check in failing["checks"])


def test_morgan_ridge_and_neural_mlp_and_protein_features():
    def rows(start, count):
        return [{"x": [float(index)] * len(FEATURES), "fp": f"{(index * 17 + 1):x}", "y": 1.5 * index + 0.5}
                for index in range(start, start + count)]

    partitions = {"train": rows(0, 20), "validation": rows(20, 5), "calibration": rows(25, 10), "test": rows(35, 5)}
    m_ridge, m_ridge_scores = fit("morgan_ridge", partitions)
    mlp, mlp_scores = fit("neural_mlp", partitions)
    assert m_ridge["method"] == "morgan_ridge"
    assert mlp["method"] == "neural_mlp"
    assert m_ridge_scores["test"]["rmse"] >= 0
    assert mlp_scores["test"]["rmse"] >= 0
    pred, sim = estimate(mlp, partitions["test"][0])
    assert isinstance(pred, float) and 0.0 <= sim <= 1.0

    feats = protein_sequence_features("MKLLVAVVAAAFVAAQ" * 10)
    assert len(feats) == 24
    assert abs(sum(feats[:20]) - 1.0) < 1e-6


def test_binary_classification_metrics_attributions_and_router_sorting():
    def clf_rows(start, count):
        rows = []
        for idx in range(start, start + count):
            y = 1.0 if idx % 2 == 0 else 0.0
            base = 2.5 if y == 1.0 else -2.5
            rows.append({
                "x": [base + (idx % 3) * 0.2] * len(FEATURES),
                "fp": f"{(0xAA00 + idx) if y == 1.0 else (0x0055 + idx):x}",
                "y": y,
            })
        return rows

    partitions = {
        "train": clf_rows(0, 24),
        "validation": clf_rows(24, 8),
        "calibration": clf_rows(32, 10),
        "test": clf_rows(42, 8),
    }
    for method in ("logistic_ridge", "morgan_logistic", "morgan_knn_clf", "neural_mlp_clf"):
        artifact, scores = fit(method, partitions)
        assert artifact["task_type"] == "classification"
        test_m = scores["test"]
        assert 0.0 <= test_m["accuracy"] <= 1.0
        assert 0.0 <= test_m["roc_auc"] <= 1.0
        assert 0.0 <= test_m["pr_auc"] <= 1.0
        assert 0.0 <= test_m["brier_score"] <= 1.0
        assert set(test_m["confusion_matrix"]) == {"tp", "fp", "tn", "fn"}
        if method in {"logistic_ridge", "morgan_logistic"}:
            attr = feature_attributions(artifact, partitions["test"][0])
            assert len(attr) == 5
        qual = qualify_metrics(scores, task_type="classification")
        assert qual["task_type"] == "classification"

    ordered = order_eligible([
        {"compatible": True, "runtime_seconds": 1.0, "cost_usd": 0.0, "name": "weak", "version": "1",
         "uncertainty": None, "validation": {"comparison_key": "k", "unit": "probability",
                                             "metrics": {"validation": {"roc_auc": 0.62, "brier_score": 0.22}}}},
        {"compatible": True, "runtime_seconds": 1.0, "cost_usd": 0.0, "name": "strong", "version": "2",
         "uncertainty": None, "validation": {"comparison_key": "k", "unit": "probability",
                                             "metrics": {"validation": {"roc_auc": 0.91, "brier_score": 0.10}}}},
    ])
    assert ordered[0]["name"] == "strong"


def test_public_moleculenet_presets():
    presets = list_public_presets()
    assert {item["id"] for item in presets} >= {"esol", "bbbp", "bace", "clintox", "tox21", "hiv"}
    csv_text = "name,p_np,smiles\ncmp1,1,CCO\ncmp2,0,c1ccccc1\ncmp3,bad,CCC\n"
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=csv_text)))
    data, digest, meta = fetch_public_preset("bbbp", client=client)
    assert len(digest) == 64
    assert meta["record_count"] == 2
    lines = data.decode("utf-8").strip().splitlines()
    assert len(lines) == 3
    assert "bbbp,1,probability" in lines[1]
