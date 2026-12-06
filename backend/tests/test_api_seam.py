"""HTTP seam tests for the FastAPI Fraud Detection service (local & Azure ML adapters)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from fraud_api.main import create_app
from fraud_api.predictor import AzureMLPredictor, LocalArtifactPredictor
from fraud_api.storage import PredictionStore
from fraud_ml.train import run_training_pipeline


@pytest.fixture()
def api_context(tmp_path: Path) -> tuple[TestClient, Path]:
    registry_dir = tmp_path / "registry"
    db_path = tmp_path / "predictions.db"

    run_training_pipeline(
        registry_dir=registry_dir,
        dataset_version="v1",
        n_samples=1200,
        min_pr_auc=0.60,
    )

    predictor = LocalArtifactPredictor(registry_dir=registry_dir)
    store = PredictionStore(db_path=db_path)
    app = create_app(predictor=predictor, store=store)
    return TestClient(app), registry_dir


def _sample_transaction(suspicious: bool = False) -> dict[str, object]:
    if suspicious:
        return {
            "amount": 4800.0,
            "hour_of_day": 3,
            "distance_from_home_km": 320.0,
            "tx_count_last_1h": 6,
            "avg_amount_30d": 120.0,
            "account_age_days": 25,
            "is_international": 1,
            "card_present": 0,
            "merchant_category": "crypto_exchange",
            "channel": "online",
        }
    return {
        "amount": 45.5,
        "hour_of_day": 14,
        "distance_from_home_km": 2.5,
        "tx_count_last_1h": 1,
        "avg_amount_30d": 60.0,
        "account_age_days": 1400,
        "is_international": 0,
        "card_present": 1,
        "merchant_category": "groceries",
        "channel": "pos",
    }


def test_health_and_model_info_report_v1(api_context: tuple[TestClient, Path]) -> None:
    client, _ = api_context

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["model_loaded"] is True

    info = client.get("/api/v1/model-info")
    assert info.status_code == 200
    body = info.json()
    assert body["model_version"] == "v1"
    assert body["predictor_backend"] == "local"
    assert body["metrics"]["pr_auc"] >= 0.60


def test_predict_scores_transaction_and_logs_metrics(
    api_context: tuple[TestClient, Path],
) -> None:
    client, _ = api_context

    normal = client.post("/api/v1/fraud/predict", json=_sample_transaction(suspicious=False))
    assert normal.status_code == 200
    normal_body = normal.json()
    assert 0.0 <= normal_body["fraud_probability"] <= 1.0
    assert normal_body["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert normal_body["recommended_action"] in {"APPROVE", "CHALLENGE_2FA", "BLOCK"}
    assert normal_body["model_version"] == "v1"

    suspicious = client.post("/api/v1/fraud/predict", json=_sample_transaction(suspicious=True))
    assert suspicious.status_code == 200
    assert suspicious.json()["fraud_probability"] > normal_body["fraud_probability"]

    metrics = client.get("/api/v1/metrics")
    assert metrics.status_code == 200
    metrics_body = metrics.json()
    assert metrics_body["total_predictions"] == 2
    assert metrics_body["predictions_by_version"]["v1"] == 2


def test_predict_rejects_invalid_payload(api_context: tuple[TestClient, Path]) -> None:
    client, _ = api_context
    invalid = _sample_transaction()
    invalid["amount"] = -10.0

    resp = client.post("/api/v1/fraud/predict", json=invalid)
    assert resp.status_code == 422


def test_hot_reload_switches_from_v1_to_v2_without_redeploying_app(
    api_context: tuple[TestClient, Path],
) -> None:
    client, registry_dir = api_context

    before = client.post("/api/v1/fraud/predict", json=_sample_transaction())
    assert before.status_code == 200
    assert before.json()["model_version"] == "v1"

    run_training_pipeline(
        registry_dir=registry_dir,
        dataset_version="v2",
        n_samples=1200,
        min_pr_auc=0.60,
    )

    reload_resp = client.post("/api/v1/admin/reload-model")
    assert reload_resp.status_code == 200
    assert reload_resp.json()["model_version"] == "v2"

    after = client.post("/api/v1/fraud/predict", json=_sample_transaction())
    assert after.status_code == 200
    assert after.json()["model_version"] == "v2"

    metrics = client.get("/api/v1/metrics").json()
    assert metrics["total_predictions"] == 2
    assert metrics["predictions_by_version"] == {"v1": 1, "v2": 1}


def test_azure_ml_predictor_forwards_to_managed_online_endpoint_and_tracks_blue_green_version(
    tmp_path: Path,
) -> None:
    captured_headers: list[dict[str, str]] = []
    endpoint_state = {"version": "v1", "prob": 0.14}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(dict(request.headers))
        body = json.loads(request.content.decode("utf-8"))
        assert "data" in body and len(body["data"]) == 1
        return httpx.Response(
            status_code=200,
            json={
                "predictions": [endpoint_state["prob"]],
                "model_version": endpoint_state["version"],
            },
        )

    transport = httpx.MockTransport(handler)
    predictor = AzureMLPredictor(
        endpoint_uri="https://fraud-detection-endpoint.eastus.inference.ml.azure.com/score",
        api_key="test-azure-ml-key",
        deployment_name="blue",
        transport=transport,
    )
    store = PredictionStore(db_path=tmp_path / "azure_predictions.db")
    client = TestClient(create_app(predictor=predictor, store=store))

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["predictor_backend"] == "azureml"
    assert health.json()["model_loaded"] is True

    first = client.post("/api/v1/fraud/predict", json=_sample_transaction(suspicious=False))
    assert first.status_code == 200
    assert first.json()["predictor_backend"] == "azureml"
    assert first.json()["model_version"] == "v1"
    assert first.json()["fraud_probability"] == 0.14
    assert captured_headers[0]["authorization"] == "Bearer test-azure-ml-key"
    assert captured_headers[0]["azureml-model-deployment"] == "blue"

    # Simulate Blue/Green traffic swap on Azure ML Managed Online Endpoint (v1 -> v2)
    endpoint_state["version"] = "v2"
    endpoint_state["prob"] = 0.89

    second = client.post("/api/v1/fraud/predict", json=_sample_transaction(suspicious=True))
    assert second.status_code == 200
    assert second.json()["model_version"] == "v2"
    assert second.json()["risk_level"] == "HIGH"
    assert second.json()["recommended_action"] == "BLOCK"

    metrics = client.get("/api/v1/metrics").json()
    assert metrics["predictions_by_version"] == {"v1": 1, "v2": 1}
