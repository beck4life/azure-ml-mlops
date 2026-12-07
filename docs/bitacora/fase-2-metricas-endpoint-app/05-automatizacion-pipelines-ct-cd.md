# 05 — Automatización de Pipelines CT/CD y Schedule en Azure ML

En esta etapa desacoplamos el **despliegue de modelos** del **despliegue del proyecto de software** y subimos los pipelines reales a Azure ML y GitHub Actions.

---

## 1. Separación de responsabilidades (3 flujos independientes)

| Flujo | Archivo | Qué lo dispara | Qué hace |
| :--- | :--- | :--- | :--- |
| **CI (Proyecto)** | [`.github/workflows/ci.yml`](../../../../.github/workflows/ci.yml) | `push` / `pull_request` | `ruff`, `mypy`, `pytest`, build React, verificación de YAMLs. |
| **CT (Entrenamiento)** | [`.github/workflows/ct-train-model.yml`](../../../../.github/workflows/ct-train-model.yml) + [`azureml/schedule-retrain.yml`](../../../../azureml/schedule-retrain.yml) | Horario semanal (`0 2 * * 0` UTC), evento `drift-detected` / `new-data-arrived` o manual | Ejecuta `azureml/pipeline.yml`, aplica Quality Gate (`PR-AUC >= 0.65`) y registra `fraud-detector:N`. |
| **CD (Solo Modelos)** | [`.github/workflows/cd-deploy-model.yml`](../../../../.github/workflows/cd-deploy-model.yml) | Fin exitoso de CT (`workflow_run`), evento `model-registered` (Event Grid) o manual | Despliega en `green` (0% tráfico), corre smoke tests contra `green`, aplica Canary (10%) y promueve a 100%. |

---

## 2. Recursos creados en vivo en Azure ML Studio (`softka-demo` / `azure-ml-mlops`)

1. **Extensión Azure ML CLI v2 instalada:** `az extension add --name ml --yes`.
2. **Pipeline Job enviado (`pipeline.yml` con `dataset_version=v2`):**
   - **Display name:** `fraud-detection-training-pipeline`
   - **Job ID:** `strong_leaf_1gmjnj3qkv`
   - **Ubicación en Studio:** **Assets → Jobs → `fraud-detection-mlops`**
3. **Schedule semanal registrado (`schedule-retrain.yml`):**
   - **Nombre:** `fraud-detection-weekly-retrain` (`is_enabled: true`)
   - **Trigger:** `cron: 0 2 * * 0` (`UTC`, domingos 02:00 UTC)
   - **Ubicación en Studio:** **Assets → Jobs → All schedules**

---

## 3. Referencia de comandos
Todos los comandos exactos para subir pipelines, schedules, registrar modelos, desplegar `blue`/`green` y configurar los GitHub Secrets están centralizados en:

- [`docs/GUIA_CT_CD_PIPELINES_AZURE_ML.md`](../../GUIA_CT_CD_PIPELINES_AZURE_ML.md)

---

Anterior: [04 — Conexión con FastAPI y React](./04-conexion-app-fastapi-react.md) · Volver al [Índice de la Fase 2](./README.md)
