import io
import json

import httpx

from app.science.baselines import FEATURES, QualificationCriteria, estimate, fit, protein_sequence_features, qualify_metrics
from app.science.chembl import curate_target_activities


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
