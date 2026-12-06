# Azure ML Fraud Detection MLOps PoC

PoC end-to-end de **MLOps desacoplado** para **detección de fraude en transacciones**, diseñado para demostrar cómo entrenar, validar, registrar, desplegar y monitorear modelos con **Azure Machine Learning (Azure ML CLI v2, Pipelines v2 y Managed Online Endpoints Blue/Green)** mientras una aplicación (**FastAPI + React/TypeScript**) desplegada en un servidor consume el modelo **sin necesidad de redesplegar la aplicación cuando el modelo cambia de `v1` a `v2`**.

## Arquitectura

- **`ml/` (Sistema MLOps desacoplado):**
  - Generador de datasets de fraude (`v1` baseline y `v2` con drift simulado).
  - Validación de contrato de datos + `sklearn.pipeline.Pipeline` (evita *training-serving skew*).
  - Selección de candidatos (`LogisticRegression` vs `HistGradientBoostingClassifier`) con **Quality Gate por PR-AUC** y logging opcional a **MLflow / Azure ML**.
  - Registro versionado local con puntero atómico `champion.json` (espejo de **Azure ML Model Registry**).
  - Script de inferencia estándar `fraud_ml.score` (`init()` / `run()`) para **Azure ML Managed Online Endpoints**.
  - Generador de manifiestos **Azure ML CLI v2** (`fraud_ml.azure_pipeline` → `azureml/`).
  - Monitor de **Data Drift (PSI)** (`fraud_ml.drift`) sobre `prediction_logs`.
- **`azureml/` (Manifiestos listos para `az ml` y Azure ML Studio):**
  - `conda.yml`, `pipeline.yml`, `endpoint.yml`, `deployment-blue.yml` (`v1`) y `deployment-green.yml` (`v2`).
- **`backend/` (FastAPI):**
  - Adaptador de inferencia único (`PredictorAdapter`): `LocalArtifactPredictor` (local/servidor con recarga en caliente `v1 → v2`) o `AzureMLPredictor` (consumo HTTPS con Bearer Token de un **Azure ML Managed Online Endpoint**).
  - Endpoints: `/api/v1/health`, `/api/v1/model-info`, `/api/v1/fraud/predict`, `/api/v1/metrics`, `/api/v1/admin/reload-model`.
- **`frontend/` (React + TypeScript + Vite):**
  - Dashboard interactivo de evaluación de fraude con presets (*Normal* / *Sospechosa*), panel de estado del modelo, métricas desglosadas por versión y botón **Recargar Modelo**.

## Guías de Prueba Paso a Paso

- **Consola, despliegue en servidor (Docker Compose) y Azure ML CLI v2 (`az ml`):** ver [docs/GUIA_CONSOLA_Y_SERVIDOR.md](docs/GUIA_CONSOLA_Y_SERVIDOR.md)
- **Plataforma web Azure Portal y Azure Machine Learning Studio (`ml.azure.com`):** ver [docs/GUIA_AZURE_STUDIO_WEB.md](docs/GUIA_AZURE_STUDIO_WEB.md)

## Quickstart Rápido (sin facturación Azure)

```bash
# 1. Instalar dependencias (Python + Frontend)
make install

# 2. Entrenar y promover el modelo champion v1
make train-v1

# 3. Levantar backend FastAPI (http://localhost:8000/docs)
make serve-backend

# 4. En otra terminal, levantar frontend ReactTS (http://localhost:5173)
make serve-frontend
```

### Desplegar en un servidor con Docker Compose

```bash
cp .env.example .env
make train-v1
make server-up
# Frontend: http://<IP-DEL-SERVIDOR>:5173
# Backend:  http://<IP-DEL-SERVIDOR>:8000/docs
```

### Ejecutar un ciclo MLOps (`v1 → v2`) sin redesplegar la app

1. Evalúa varias transacciones en la UI (`http://localhost:5173`) y verifica `Versión Activa: v1`.
2. Revisa drift sobre los logs registrados:
   ```bash
   make check-drift
   ```
3. Sin detener ni redesplegar backend ni frontend, entrena y promueve `v2`:
   ```bash
   make retrain-v2
   ```
4. Haz clic en **Recargar Modelo** en la UI (o llama `POST /api/v1/admin/reload-model`) y evalúa otra transacción: verás `v2` y métricas separadas para `v1` y `v2`.

## Tests, Linter y Typecheck

```bash
make test
make lint
make typecheck
```
