"""Azure Machine Learning CLI v2 manifest generator (Pipeline, Environment, Online Endpoint)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml


def _conda_spec() -> dict[str, Any]:
    return {
        "name": "fraud-mlops-env",
        "channels": ["conda-forge"],
        "dependencies": [
            "python=3.12",
            "pip",
            {
                "pip": [
                    "scikit-learn>=1.5.2",
                    "pandas>=2.2.3",
                    "numpy>=2.1.0",
                    "joblib>=1.4.2",
                    "mlflow-skinny",
                    "azureml-mlflow",
                    "azureml-inference-server-http>=1.3.0",
                ]
            },
        ],
    }


def _pipeline_spec() -> dict[str, Any]:
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/pipelineJob.schema.json",
        "type": "pipeline",
        "display_name": "fraud-detection-training-pipeline",
        "experiment_name": "fraud-detection-mlops",
        "description": (
            "End-to-end Azure ML training, PR-AUC quality gate, and model registration pipeline."
        ),
        "inputs": {
            "dataset_version": "v1",
            "n_samples": 3000,
            "min_pr_auc": 0.65,
        },
        "outputs": {
            "promoted_model": {
                "type": "custom_model",
                "mode": "rw_mount",
            }
        },
        "settings": {
            "default_compute": "azureml:cpu-cluster",
        },
        "jobs": {
            "train_and_register": {
                "type": "command",
                "code": "../ml/src",
                "environment": {
                    "image": "mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest",
                    "conda_file": "./conda.yml",
                },
                "command": (
                    "PYTHONPATH=. python -m fraud_ml.train "
                    "--dataset-version ${{inputs.dataset_version}} "
                    "--n-samples ${{inputs.n_samples}} "
                    "--min-pr-auc ${{inputs.min_pr_auc}} "
                    "--registry-dir ./tmp_registry "
                    "--output-model-dir ${{outputs.promoted_model}}"
                ),
                "inputs": {
                    "dataset_version": "${{parent.inputs.dataset_version}}",
                    "n_samples": "${{parent.inputs.n_samples}}",
                    "min_pr_auc": "${{parent.inputs.min_pr_auc}}",
                },
                "outputs": {
                    "promoted_model": "${{parent.outputs.promoted_model}}",
                },
            }
        },
    }


def _endpoint_spec() -> dict[str, Any]:
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/managedOnlineEndpoint.schema.json",
        "name": "fraud-detection-endpoint",
        "description": "Decoupled Fraud Detection Managed Online Endpoint (Blue/Green MLOps).",
        "auth_mode": "key",
    }


def _deployment_spec(name: str, model_version: str) -> dict[str, Any]:
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/managedOnlineDeployment.schema.json",
        "name": name,
        "endpoint_name": "fraud-detection-endpoint",
        "model": f"azureml:fraud-detector:{model_version}",
        "code_configuration": {
            "code": "../ml/src/fraud_ml",
            "scoring_script": "score.py",
        },
        "environment": {
            "image": "mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest",
            "conda_file": "./conda.yml",
        },
        "instance_type": "Standard_D2as_v4",
        "instance_count": 1,
    }


def _schedule_spec() -> dict[str, Any]:
    return {
        "$schema": "https://azuremlschemas.azureedge.net/latest/schedule.schema.json",
        "name": "fraud-detection-weekly-retrain",
        "display_name": "Weekly Fraud Detection Continuous Training (CT)",
        "description": (
            "Executes the Azure ML training & quality-gate pipeline every Sunday at 02:00 UTC."
        ),
        "trigger": {
            "type": "cron",
            "expression": "0 2 * * 0",
            "time_zone": "UTC",
        },
        "create_job": "./pipeline.yml",
    }


def export_azure_ml_specs(output_dir: Path = Path("azureml")) -> list[Path]:
    """Write Azure ML CLI v2 YAML manifests for pipelines, schedules, and deployments."""
    output_dir.mkdir(parents=True, exist_ok=True)
    specs: dict[str, dict[str, Any]] = {
        "conda.yml": _conda_spec(),
        "pipeline.yml": _pipeline_spec(),
        "schedule-retrain.yml": _schedule_spec(),
        "endpoint.yml": _endpoint_spec(),
        "deployment-blue.yml": _deployment_spec(name="blue", model_version="1"),
        "deployment-green.yml": _deployment_spec(name="green", model_version="2"),
    }

    written: list[Path] = []
    for filename, doc in specs.items():
        path = output_dir / filename
        path.write_text(
            yaml.safe_dump(doc, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Azure ML CLI v2 YAML manifests.")
    parser.add_argument("--output-dir", type=Path, default=Path("azureml"))
    args = parser.parse_args()
    files = export_azure_ml_specs(output_dir=args.output_dir)
    for path in files:
        print(f"Exported {path}")


if __name__ == "__main__":
    main()
