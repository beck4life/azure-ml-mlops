"""Inference adapter seam: LocalArtifactPredictor (free local) and AzureMLPredictor (Azure ML)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
import joblib
import pandas as pd


@dataclass(frozen=True)
class ModelMetadata:
    model_version: str
    model_name: str
    dataset_version: str
    predictor_backend: str
    metrics: dict[str, float]
    promoted_at: str


class PredictorAdapter(Protocol):
    """Stable inference boundary decoupling the FastAPI app from model deployment."""

    @property
    def backend_name(self) -> str: ...

    @property
    def is_loaded(self) -> bool: ...

    def metadata(self) -> ModelMetadata: ...

    def predict_proba(self, features: dict[str, Any]) -> float: ...

    def reload(self) -> ModelMetadata: ...


class LocalArtifactPredictor:
    """Loads the active champion model from the local versioned registry.

    Supports zero-downtime hot-reload when the MLOps pipeline promotes a new version.
    """

    def __init__(self, registry_dir: Path) -> None:
        self._registry_dir = registry_dir
        self._pipeline: Any = None
        self._meta: ModelMetadata | None = None
        if (self._registry_dir / "champion.json").exists():
            self.reload()

    @property
    def backend_name(self) -> str:
        return "local"

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None and self._meta is not None

    def reload(self) -> ModelMetadata:
        champion_path = self._registry_dir / "champion.json"
        if not champion_path.exists():
            raise FileNotFoundError(f"Champion metadata not found at {champion_path}")

        raw = json.loads(champion_path.read_text(encoding="utf-8"))
        model_path = Path(raw["model_path"])
        if not model_path.exists():
            model_path = self._registry_dir / "versions" / raw["model_version"] / "model.joblib"

        self._pipeline = joblib.load(model_path)
        self._meta = ModelMetadata(
            model_version=str(raw["model_version"]),
            model_name=str(raw["model_name"]),
            dataset_version=str(raw["dataset_version"]),
            predictor_backend=self.backend_name,
            metrics={k: float(v) for k, v in raw.get("metrics", {}).items()},
            promoted_at=str(raw.get("promoted_at", "")),
        )
        return self._meta

    def metadata(self) -> ModelMetadata:
        if self._meta is None:
            raise RuntimeError("No champion model loaded. Run training and reload.")
        return self._meta

    def predict_proba(self, features: dict[str, Any]) -> float:
        if self._pipeline is None:
            raise RuntimeError("No champion model loaded. Run training and reload.")
        frame = pd.DataFrame([features])
        prob = float(self._pipeline.predict_proba(frame)[0, 1])
        return max(0.0, min(1.0, prob))


class AzureMLPredictor:
    """Forwards prediction requests to a live Azure ML Managed Online Endpoint."""

    def __init__(
        self,
        endpoint_uri: str,
        api_key: str,
        deployment_name: str = "",
        version_label: str = "azureml-endpoint",
        timeout_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._endpoint_uri = endpoint_uri.strip()
        self._api_key = api_key.strip()
        self._deployment_name = deployment_name.strip()
        self._default_version_label = version_label
        self._active_version = version_label
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._client = self._build_client()

    def _build_client(self) -> httpx.Client:
        return httpx.Client(timeout=self._timeout_seconds, transport=self._transport)

    @property
    def backend_name(self) -> str:
        return "azureml"

    @property
    def is_loaded(self) -> bool:
        return bool(self._endpoint_uri and self._api_key)

    def reload(self) -> ModelMetadata:
        self._client.close()
        self._client = self._build_client()
        return self.metadata()

    def metadata(self) -> ModelMetadata:
        deployment_suffix = f" ({self._deployment_name})" if self._deployment_name else ""
        return ModelMetadata(
            model_version=self._active_version,
            model_name=f"azureml-endpoint{deployment_suffix}",
            dataset_version="azure-ml-managed",
            predictor_backend=self.backend_name,
            metrics={},
            promoted_at="managed-by-azure-ml",
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        if self._deployment_name:
            headers["azureml-model-deployment"] = self._deployment_name
        return headers

    def predict_proba(self, features: dict[str, Any]) -> float:
        if not self.is_loaded:
            raise RuntimeError(
                "Azure ML endpoint is not configured. "
                "Set AZURE_ML_ENDPOINT_URI and AZURE_ML_API_KEY."
            )

        response = self._client.post(
            self._endpoint_uri,
            headers=self._headers(),
            json={"data": [features]},
        )
        response.raise_for_status()
        raw_body: Any = response.json()
        if isinstance(raw_body, str):
            raw_body = json.loads(raw_body)

        if isinstance(raw_body, dict):
            if "model_version" in raw_body and raw_body["model_version"]:
                self._active_version = str(raw_body["model_version"])
            if "predictions" in raw_body and raw_body["predictions"]:
                first = raw_body["predictions"][0]
                prob = float(first[-1] if isinstance(first, list) else first)
            elif "fraud_probability" in raw_body:
                prob = float(raw_body["fraud_probability"])
            else:
                raise ValueError(f"Unexpected Azure ML response payload: {raw_body}")
        elif isinstance(raw_body, list) and raw_body:
            first = raw_body[0]
            prob = float(first[-1] if isinstance(first, list) else first)
        else:
            prob = float(raw_body)

        return max(0.0, min(1.0, prob))
