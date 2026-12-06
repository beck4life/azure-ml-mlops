"""Azure Machine Learning Managed Online Endpoint scoring script (init/run contract)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

_MODEL: Any = None
_MODEL_VERSION: str = "azureml-model"


def _find_model_file(base_dir: Path) -> Path:
    direct = base_dir / "model.joblib"
    if direct.exists():
        return direct
    matches = sorted(base_dir.rglob("model.joblib"))
    if not matches:
        raise FileNotFoundError(f"Could not locate model.joblib inside {base_dir}")
    return matches[0]


def init() -> None:
    """Called once by Azure ML when the Managed Online Deployment container starts."""
    global _MODEL, _MODEL_VERSION

    model_dir_env = os.getenv("AZUREML_MODEL_DIR", "artifacts/registry/versions/v1")
    model_dir = Path(model_dir_env)
    model_path = _find_model_file(model_dir)
    _MODEL = joblib.load(model_path)

    metadata_path = model_path.parent / "metadata.json"
    if metadata_path.exists():
        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        _MODEL_VERSION = str(meta.get("model_version", "azureml-model"))
    else:
        _MODEL_VERSION = os.getenv("AZUREML_DEPLOYMENT_NAME", "azureml-model")


def run(raw_data: str | bytes | dict[str, Any]) -> str:
    """Score incoming JSON payloads sent to the Azure ML Managed Online Endpoint.

    Accepts {"data": [{...}]} or {"instances": [{...}]} and returns JSON with
    fraud probabilities and the active model_version.
    """
    if _MODEL is None:
        raise RuntimeError("Model not initialized. Call init() before run().")

    if isinstance(raw_data, bytes):
        payload = json.loads(raw_data.decode("utf-8"))
    elif isinstance(raw_data, str):
        payload = json.loads(raw_data)
    else:
        payload = raw_data

    records = payload.get("data") or payload.get("instances")
    if not isinstance(records, list) or not records:
        raise ValueError("Payload must contain a non-empty 'data' or 'instances' list.")

    frame = pd.DataFrame(records)
    probs = [round(float(p), 6) for p in _MODEL.predict_proba(frame)[:, 1]]
    return json.dumps({"predictions": probs, "model_version": _MODEL_VERSION})
