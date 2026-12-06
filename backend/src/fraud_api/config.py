"""Backend configuration via environment variables."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    predictor_backend: Literal["local", "azureml"] = "local"
    registry_dir: Path = Path("artifacts/registry")
    db_path: Path = Path("artifacts/predictions.db")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Azure ML Managed Online Endpoint settings (used when predictor_backend == "azureml")
    azure_ml_endpoint_uri: str = ""
    azure_ml_api_key: str = ""
    azure_ml_deployment_name: str = ""
    azure_ml_model_version_label: str = "azureml-endpoint"
    azure_ml_timeout_seconds: float = 10.0
