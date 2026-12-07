# Guía en Plataforma Web: Azure Portal y Azure Machine Learning Studio

Esta guía explica cómo operar visualmente el PoC y ejecutar un **ciclo completo de MLOps (`v1 → v2`)** usando la plataforma web de **Azure Portal (`portal.azure.com`)** y **Azure Machine Learning Studio (`ml.azure.com`)**, conectado a tu aplicación FastAPI + React desplegada en el servidor.

---

## Paso 1: Crear el Workspace en Azure Portal

1. Ingresa a [https://portal.azure.com](https://portal.azure.com).
2. En el buscador superior escribe **Azure Machine Learning** y haz clic en **Create → New workspace**.
3. Completa:
   - **Resource group:** crea uno nuevo, por ejemplo `rg-fraud-mlops-poc`.
   - **Workspace name:** `mlw-fraud-mlops-poc`.
   - **Region:** `East US` (o tu región más cercana).
4. Haz clic en **Review + create → Create**.
5. Al terminar el despliegue, haz clic en **Go to resource** y luego en el botón azul **Launch studio** (abre [https://ml.azure.com](https://ml.azure.com)).

---

## Paso 2: Crear el Compute Cluster en Azure ML Studio

1. En el menú lateral izquierdo de **Azure ML Studio**, ve a **Manage → Compute**.
2. Selecciona la pestaña **Compute clusters** y haz clic en **+ New**.
3. Configura:
   - **Virtual machine tier:** Dedicated.
   - **Virtual machine size:** `Standard_D2as_v4`.
   - **Compute name:** `cpu-cluster`.
   - **Minimum number of nodes:** `0` (para que no cobre cuando no esté entrenando).
   - **Maximum number of nodes:** `2`.
4. Haz clic en **Create**.

---

## Paso 3: Entrenar y auditar el modelo `v1` en Jobs / Pipelines

> Puedes lanzar el pipeline desde consola (`az ml job create --file azureml/pipeline.yml --set inputs.dataset_version=v1`) o directamente desde la terminal integrada de **Azure ML Studio → Notebooks → Terminal**.

1. En el menú izquierdo, ve a **Assets → Jobs**.
2. Abre el experimento **`fraud-detection-mlops`** y selecciona el run `fraud-detection-training-pipeline`.
3. En la vista gráfica del pipeline:
   - Haz clic en el nodo **`train_and_register`**.
   - Revisa la pestaña **Metrics** para inspeccionar `pr_auc`, `roc_auc`, `precision`, `recall` y `f1` (registrados vía MLflow).
   - Revisa **Outputs + logs → promoted_model** para verificar que se generaron `model.joblib` y `metadata.json`.
4. Haz clic en **+ Register model** (botón superior dentro del job):
   - **Model type:** `Unspecified type (custom_model)`.
   - **Job output:** selecciona `promoted_model`.
   - **Name:** `fraud-detector`.
   - **Version:** `1`.
   - Haz clic en **Register**.

---

## Paso 4: Verificar el Model Registry

1. En el menú izquierdo, entra a **Assets → Models**.
2. Haz clic en **`fraud-detector`** y confirma que aparece la **Versión 1** con sus artefactos (`model.joblib`, `metadata.json`).

---

## Paso 5: Crear el Managed Online Endpoint (`blue` = `v1`) y probarlo en la web

1. En el menú izquierdo, ve a **Assets → Endpoints**.
2. En la pestaña **Real-time endpoints**, haz clic en **+ Create**.
3. Configura el endpoint y el primer deployment:
   - **Endpoint name:** `fraud-detection-endpoint`.
   - **Compute type:** Managed.
   - **Authentication type:** Key-based authentication.
   - **Model:** selecciona `fraud-detector` versión `1`.
   - **Deployment name:** `blue`.
   - **Scoring script:** sube `ml/src/fraud_ml/score.py` (carpeta `ml/src/fraud_ml`).
   - **Environment:** crea/selecciona el entorno usando `azureml/conda.yml` sobre la imagen base `mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest`.
   - **Virtual machine:** `Standard_D2as_v4`, **Instance count:** `1`.
   - **Traffic:** `100%` para `blue`.
4. Haz clic en **Create** y espera a que el estado cambie a **Succeeded**.

### Probar el modelo directamente en la web de Azure ML Studio

1. Abre **`fraud-detection-endpoint`** y ve a la pestaña **Test**.
2. Pega el siguiente JSON de prueba y haz clic en **Test**:
   ```json
   {
     "data": [
       {
         "amount": 4800.0,
         "hour_of_day": 3,
         "distance_from_home_km": 320.0,
         "tx_count_last_1h": 6,
         "avg_amount_30d": 120.0,
         "account_age_days": 25,
         "is_international": 1,
         "card_present": 0,
         "merchant_category": "crypto_exchange",
         "channel": "online"
       }
     ]
   }
   ```
3. Verifica la respuesta con la probabilidad de fraude y `"model_version": "v1"`.

---

## Paso 6: Conectar tu aplicación del servidor desde la pestaña *Consume*

1. Dentro del endpoint **`fraud-detection-endpoint`**, abre la pestaña **Consume**.
2. Copia:
   - **REST endpoint** (`https://fraud-detection-endpoint.<region>.inference.ml.azure.com/score`)
   - **Primary key**
3. En tu servidor donde corre la app (`docker compose`), pega ambos valores en `.env`:
   ```dotenv
   PREDICTOR_BACKEND=azureml
   AZURE_ML_ENDPOINT_URI=<REST endpoint copiado>
   AZURE_ML_API_KEY=<Primary key copiada>
   AZURE_ML_DEPLOYMENT_NAME=
   ```
4. Aplica la configuración con `docker compose up -d backend` y evalúa una transacción en tu dashboard web (`http://<IP-DEL-SERVIDOR>:5173`): verás `Backend de Inferencia: azureml` y `v1`.

---

## Paso 7: Completar el ciclo MLOps `v1 → v2` (Blue/Green Swap en la Web)

1. Lanza un nuevo run del pipeline con `dataset_version=v2` (desde **Jobs → Resubmit** cambiando el input `dataset_version` de `v1` a `v2`, o desde la terminal de Studio).
2. Cuando termine el job, verifica en **Metrics** que pasó el Quality Gate y haz clic en **+ Register model** con el mismo nombre **`fraud-detector`** (Azure ML asignará automáticamente la **Versión 2**).
3. Ve a **Assets → Endpoints → `fraud-detection-endpoint`** y haz clic en **+ Add deployment**:
   - **Deployment name:** `green`.
   - **Model:** `fraud-detector` versión `2`.
   - Mismo `score.py`, entorno y VM (`Standard_D2as_v4`, 1 instancia).
   - Deja el tráfico inicial de `green` en `0%` hasta que quede en estado **Succeeded**.
4. Haz clic en **Update traffic** en la barra superior del endpoint:
   - Cambia `blue` a **`0%`** y `green` a **`100%`**.
   - Haz clic en **Update**.
5. Regresa a tu aplicación web desplegada en el servidor (`http://<IP-DEL-SERVIDOR>:5173`) **sin redesplegar ni reiniciar nada** y evalúa una nueva transacción:
   - Verás que la predicción ahora responde con **`v2`**.
   - El panel de métricas mostrará conteos separados para `v1` y `v2`.
6. En **Azure ML Studio → Endpoints → `fraud-detection-endpoint` → Monitoring**, podrás revisar latencia, códigos HTTP y tráfico por deployment (`blue` vs `green`).

---

## Paso 8: Eliminar el endpoint al finalizar el PoC

Para evitar cargos por horas de cómputo del Online Endpoint:
1. Ve a **Assets → Endpoints → `fraud-detection-endpoint`**.
2. Haz clic en **Delete** y confirma.
