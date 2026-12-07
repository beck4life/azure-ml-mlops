# Guía de Automatización MLOps: CI (App) vs CT (Entrenamiento) vs CD (Modelos)

Esta arquitectura separa completamente el **ciclo de vida del proyecto de software** del **ciclo de vida de los modelos de Machine Learning**.

---

## 1. Arquitectura de 3 pipelines desacoplados

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ 1. CI DEL PROYECTO (.github/workflows/ci.yml)                              │
│    Disparador: push / pull_request en GitHub                               │
│    Hace: ruff, mypy, pytest, build React, verifica YAMLs                   │
│    NO despliega modelos ni toca producción                                 │
└────────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────────┐
│ 2. CT — CONTINUOUS TRAINING                                                │
│    (.github/workflows/ct-train-model.yml + azureml/schedule-retrain.yml)   │
│    Disparadores:                                                           │
│      • Tiempo (cada domingo 02:00 UTC)                                     │
│      • Data Drift (PSI >= 0.20 en drift.py) o datos nuevos                 │
│      • Manual (workflow_dispatch)                                          │
│    Hace:                                                                   │
│      Azure ML Pipeline (pipeline.yml) → Entrena → MLflow → Quality Gate    │
│      (PR-AUC >= 0.65) → Si pasa: registra fraud-detector:N en Registry     │
└──────────────────────────────────┬─────────────────────────────────────────┘
                                   │ Modelo nuevo registrado (fraud-detector:N)
                                   ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ 3. CD — CONTINUOUS DEPLOYMENT DE MODELOS                                   │
│    (.github/workflows/cd-deploy-model.yml)                                 │
│    Disparadores:                                                           │
│      • Fin exitoso de CT (workflow_run)                                    │
│      • Evento model-registered (repository_dispatch / Azure Event Grid)    │
│      • Manual (workflow_dispatch eligiendo versión y blue/green)           │
│    Hace:                                                                   │
│      Despliega en green (0% tráfico) → Smoke Test directo a green          │
│      → Canary (10% green / 90% blue) → Swap 100% green                     │
│    (Si falla cualquier test, blue sigue sirviendo el 100% sin downtime)    │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Configuración única para activarlo en GitHub + Azure

### Paso A: Crear un Service Principal en Azure (con permisos sobre tu Resource Group)
Ejecuta una sola vez en Azure Cloud Shell o tu terminal con Azure CLI:

```bash
az ad sp create-for-rbac \
  --name "sp-fraud-mlops-github" \
  --role contributor \
  --scopes /subscriptions/<TU_SUBSCRIPTION_ID>/resourceGroups/softka-demo \
  --sdk-auth
```

Copia el JSON completo que imprime ese comando.

### Paso B: Cargar Secrets y Variable en tu repositorio de GitHub
En GitHub → **Settings → Secrets and variables → Actions**:

1. **Secrets (pestaña *Secrets*):**
   - `AZURE_CREDENTIALS`: pega el JSON completo del Paso A.
   - `AZURE_SUBSCRIPTION_ID`: `181cfad1-27ea-4cda-a249-4acb86103ae2`
   - `AZURE_RESOURCE_GROUP`: `softka-demo`
   - `AZURE_ML_WORKSPACE`: nombre de tu workspace de Azure ML.
2. **Variables (pestaña *Variables*):**
   - `AZURE_ML_ENDPOINT_NAME`: `fraud-endpoint-gb-02` *(opcional; si no la defines usa `fraud-endpoint-gb-02` por defecto)*.

---

## 3. Cómo usar cada caso en la práctica

### Caso 1: Reentrenamiento periódico automático (Azure ML Schedule)
- Desde GitHub Actions → **CT — Continuous Training** → **Run workflow** → marca `register_schedule: true` (o ejecuta `az ml schedule create --file azureml/schedule-retrain.yml`).
- Queda registrado en **Azure ML Studio → Jobs → Schedules** y correrá todos los domingos a las 02:00 UTC automáticamente.

### Caso 2: Reentrenamiento por Data Drift (`drift.py`) o datos nuevos
Cuando tu monitor de drift detecta `PSI >= 0.20` (o llega un batch nuevo), dispara el evento `drift-detected` contra la API de GitHub:

```bash
curl -X POST \
  -H "Authorization: Bearer <GITHUB_TOKEN>" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/<OWNER>/<REPO>/dispatches \
  -d '{"event_type": "drift-detected", "client_payload": {"dataset_version": "v2"}}'
```

### Caso 3: Liberar un nuevo modelo ya registrado (solo CD de modelos)
- Si CT termina con éxito, **CD — Continuous Deployment (Models Only)** se dispara solo.
- Si quieres conectar un registro hecho directamente desde un **Azure ML Schedule**, configura una suscripción de **Azure Event Grid** sobre el evento `Microsoft.MachineLearningServices.ModelRegistered` apuntando a `repository_dispatch` con `event_type: "model-registered"`.
- También puedes lanzarlo manualmente desde GitHub Actions eligiendo `model_version`, `target_deployment` (`green`/`blue`), `canary_percent` (`10%`) y `auto_promote_100`.
