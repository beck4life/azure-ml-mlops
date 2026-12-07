# Guía de Consola y Despliegue en Servidor (`azure-ml-mlops`)

Esta guía explica paso a paso cómo:
1. **Desplegar la aplicación en un servidor** (VM Linux, servidor propio o Azure VM) usando Docker Compose.
2. **Ejecutar un ciclo completo de MLOps en consola (modo local/servidor sin costo en Azure)**.
3. **Ejecutar el ciclo completo de MLOps con Azure Machine Learning usando consola (`az ml` CLI v2)** y conectar la aplicación desplegada en el servidor al **Managed Online Endpoint** de Azure ML con cambio *Blue/Green* (`v1 → v2`) sin redesplegar la aplicación.

---

## Parte 1: Desplegar la aplicación en un servidor (Docker Compose)

### Prerrequisitos en el servidor
- Docker Engine + Docker Compose v2 (`docker compose version`)
- `git` y `uv` (o Python 3.12+) para ejecutar comandos MLOps locales si usas el modo `local`.
- Puertos abiertos en el firewall del servidor: `5173` (Frontend) y `8000` (Backend FastAPI).

### Paso 1.1: Clonar/copiar el proyecto y configurar `.env`

```bash
cd azure-ml-mlops
cp .env.example .env
```

Si accedes desde otra máquina a tu servidor (por ejemplo IP `203.0.113.10`), edita `.env`:

```dotenv
PREDICTOR_BACKEND=local
CORS_ORIGINS=http://203.0.113.10:5173,http://localhost:5173
VITE_API_BASE_URL=http://203.0.113.10:8000
```

### Paso 1.2: Entrenar el modelo inicial `v1` y levantar el servidor

```bash
# Entrena y promueve el primer modelo champion (v1) en artifacts/registry/
make install
make train-v1

# Construye y levanta backend + frontend en segundo plano
make server-up
```

Verifica que los contenedores estén sanos:

```bash
docker compose ps
curl -s http://localhost:8000/api/v1/health
curl -s http://localhost:8000/api/v1/model-info
```

Abre en tu navegador `http://<IP-DEL-SERVIDOR>:5173`. Verás `Versión Activa: v1` y `Backend de Inferencia: local`.

---

## Parte 2: Ciclo completo de MLOps en el servidor (sin facturación Azure)

### Paso 2.1: Generar inferencias con `v1` desde consola

```bash
# Transacción normal
curl -s -X POST http://localhost:8000/api/v1/fraud/predict \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 45.5,
    "hour_of_day": 14,
    "distance_from_home_km": 2.5,
    "tx_count_last_1h": 1,
    "avg_amount_30d": 60.0,
    "account_age_days": 1400,
    "is_international": 0,
    "card_present": 1,
    "merchant_category": "groceries",
    "channel": "pos"
  }'

# Transacción sospechosa (simula tráfico desplazado)
curl -s -X POST http://localhost:8000/api/v1/fraud/predict \
  -H "Content-Type: application/json" \
  -d '{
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
  }'
```

### Paso 2.2: Evaluar Data Drift (PSI)

```bash
make check-drift
```

Verás un JSON con `max_psi`, `feature_psi` y `retrain_recommended`.

### Paso 2.3: Reentrenar y promover `v2` (con Quality Gate por PR-AUC)

Sin detener ni reconstruir `docker compose`:

```bash
make retrain-v2
```

### Paso 2.4: Recargar modelo en caliente y comprobar `v1 → v2` sin redesplegar

```bash
curl -s -X POST http://localhost:8000/api/v1/admin/reload-model
```

Vuelve a ejecutar una predicción (`POST /api/v1/fraud/predict`) o usa el dashboard web, y consulta las métricas:

```bash
curl -s http://localhost:8000/api/v1/metrics
```

Verás `predictions_by_version` con conteos separados para `v1` y `v2`, sin haber reiniciado la app.

---

## Parte 3: Ciclo completo de MLOps en Azure Machine Learning por consola (`az ml` CLI v2)

### Prerrequisitos
- Cuenta de Azure con suscripción activa.
- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) instalado.

### Paso 3.1: Iniciar sesión e instalar la extensión `ml`

```bash
az login
az extension add -n ml --yes
```

Define tus variables de entorno (cambia los nombres si es necesario):

```bash
export AZ_SUBSCRIPTION_ID="<TU-SUBSCRIPTION-ID>"
export AZ_RESOURCE_GROUP="rg-fraud-mlops-poc"
export AZ_LOCATION="eastus"
export AZ_WORKSPACE="mlw-fraud-mlops-poc"

az account set --subscription "$AZ_SUBSCRIPTION_ID"
```

### Paso 3.2: Crear Resource Group, Workspace de Azure ML y Compute Cluster

```bash
az group create --name "$AZ_RESOURCE_GROUP" --location "$AZ_LOCATION"

az ml workspace create \
  --name "$AZ_WORKSPACE" \
  --resource-group "$AZ_RESOURCE_GROUP" \
  --location "$AZ_LOCATION"

az configure --defaults group="$AZ_RESOURCE_GROUP" workspace="$AZ_WORKSPACE"

az ml compute create \
  --name cpu-cluster \
  --type amlcompute \
  --min-instances 0 \
  --max-instances 2 \
  --size Standard_D2as_v4
```

### Paso 3.3: Ejecutar el Pipeline `v1` y registrar `fraud-detector:1`

Primero asegúrate de tener los manifiestos actualizados en `azureml/`:

```bash
make export-azure-specs
```

Lanza el **Azure ML Pipeline Job** para `v1`:

```bash
JOB_V1=$(az ml job create \
  --file azureml/pipeline.yml \
  --set inputs.dataset_version=v1 \
  --query name -o tsv)

echo "Job v1 lanzado: $JOB_V1"
az ml job stream --name "$JOB_V1"
```

Una vez completado (`Completed`), registra el modelo generado en el **Azure ML Model Registry** como versión `1`:

```bash
az ml model create \
  --name fraud-detector \
  --version 1 \
  --type custom_model \
  --path "azureml://jobs/$JOB_V1/outputs/promoted_model"
```

### Paso 3.4: Desplegar Managed Online Endpoint + Deployment `blue` (`v1`)

```bash
az ml online-endpoint create --file azureml/endpoint.yml

az ml online-deployment create \
  --file azureml/deployment-blue.yml \
  --all-traffic
```

Prueba el endpoint directamente desde consola:

```bash
az ml online-endpoint invoke \
  --name fraud-detection-endpoint \
  --request-file <(echo '{"data":[{"amount":4800.0,"hour_of_day":3,"distance_from_home_km":320.0,"tx_count_last_1h":6,"avg_amount_30d":120.0,"account_age_days":25,"is_international":1,"card_present":0,"merchant_category":"crypto_exchange","channel":"online"}]}')
```

### Paso 3.5: Conectar la app desplegada en el servidor al Endpoint de Azure ML

Obtén el URI y la Primary Key del endpoint:

```bash
ENDPOINT_URI=$(az ml online-endpoint show --name fraud-detection-endpoint --query scoring_uri -o tsv)
ENDPOINT_KEY=$(az ml online-endpoint get-credentials --name fraud-detection-endpoint --query primaryKey -o tsv)
echo "URI: $ENDPOINT_URI"
```

Actualiza el `.env` de tu servidor con:

```dotenv
PREDICTOR_BACKEND=azureml
AZURE_ML_ENDPOINT_URI=<PEGA-AQUI-ENDPOINT_URI>
AZURE_ML_API_KEY=<PEGA-AQUI-ENDPOINT_KEY>
# Deja AZURE_ML_DEPLOYMENT_NAME vacío para respetar las reglas de tráfico Blue/Green del endpoint
AZURE_ML_DEPLOYMENT_NAME=
```

Reinicia únicamente el backend para aplicar las credenciales de Azure ML:

```bash
docker compose up -d backend
```

Evalúa una transacción desde la UI (`http://<IP-DEL-SERVIDOR>:5173`): verás `Backend de Inferencia: azureml` y `model_version: v1`.

### Paso 3.6: Ejecutar el ciclo MLOps `v2` y hacer Blue/Green Swap sin tocar la app

1. Ejecuta el pipeline con el dataset desplazado `v2`:
   ```bash
   JOB_V2=$(az ml job create \
     --file azureml/pipeline.yml \
     --set inputs.dataset_version=v2 \
     --query name -o tsv)

   az ml job stream --name "$JOB_V2"
   ```

2. Registra el nuevo modelo como versión `2`:
   ```bash
   az ml model create \
     --name fraud-detector \
     --version 2 \
     --type custom_model \
     --path "azureml://jobs/$JOB_V2/outputs/promoted_model"
   ```

3. Crea el deployment `green` (`v2`) con 0% de tráfico inicial (canary seguro):
   ```bash
   az ml online-deployment create --file azureml/deployment-green.yml
   ```

4. Mueve el 100% del tráfico de `blue` (`v1`) a `green` (`v2`) **sin tocar ni redesplegar la aplicación del servidor**:
   ```bash
   az ml online-endpoint update \
     --name fraud-detection-endpoint \
     --traffic "blue=0 green=100"
   ```

5. Vuelve a evaluar una transacción en la app web (`http://<IP-DEL-SERVIDOR>:5173`): verás que la predicción ahora responde con **`v2`** y las métricas acumulan tanto `v1` como `v2`.

### Paso 3.7: Limpieza de recursos para evitar costos innecesarios

```bash
az ml online-endpoint delete --name fraud-detection-endpoint --yes
az group delete --name "$AZ_RESOURCE_GROUP" --yes --no-wait
```

---

## Parte 4: Automatización de Pipelines (CT/CD) y Schedules desde Consola

Esta sección documenta cómo configurar y operar desde la terminal los **pipelines automatizados** (desacoplando el entrenamiento y despliegue de modelos del despliegue de la app).

### Paso 4.1: Registrar Resource Providers necesarios (primera vez en la suscripción)

Evita el error `SubscriptionNotRegistered` al crear Managed Online Endpoints:

```bash
az provider register --namespace Microsoft.Cdn
az provider register --namespace Microsoft.PolicyInsights

# Verificar que ambos estén en estado Registered
az provider show --namespace Microsoft.Cdn --query registrationState -o tsv
az provider show --namespace Microsoft.PolicyInsights --query registrationState -o tsv
```

### Paso 4.2: Configurar contexto por defecto y regenerar manifiestos

```bash
az login
az extension add --name ml --yes
az account set --subscription "181cfad1-27ea-4cda-a249-4acb86103ae2"
az configure --defaults group=softka-demo workspace=azure-ml-mlops

# Regenera azureml/*.yml (incluye pipeline.yml y schedule-retrain.yml)
make export-azure-specs
```

### Paso 4.3: Subir y ejecutar el Pipeline de entrenamiento + Quality Gate (`pipeline.yml`)

```bash
# Enviar pipeline (aparece en Azure ML Studio -> Assets -> Jobs -> fraud-detection-mlops)
JOB_NAME=$(az ml job create \
  --file azureml/pipeline.yml \
  --set inputs.dataset_version=v2 \
  --set inputs.min_pr_auc=0.65 \
  --query name -o tsv)

echo "Pipeline Job creado: $JOB_NAME"

# Seguir los logs en tiempo real desde consola
az ml job stream --name "$JOB_NAME"

# Registrar el modelo solo si el job terminó en Completed
az ml model create \
  --name fraud-detector \
  --type custom_model \
  --path "azureml://jobs/$JOB_NAME/outputs/promoted_model"
```

### Paso 4.4: Registrar y administrar el Schedule semanal en Azure ML (`schedule-retrain.yml`)

```bash
# Crear el Schedule (aparece en Assets -> Jobs -> All schedules)
az ml schedule create --file azureml/schedule-retrain.yml

# Ver schedules activos
az ml schedule list -o table

# Actualizar si editas el cron o pipeline.yml
az ml schedule update --file azureml/schedule-retrain.yml

# Pausar o reactivar para controlar costos
az ml schedule disable --name fraud-detection-weekly-retrain
az ml schedule enable --name fraud-detection-weekly-retrain
```

### Paso 4.5: Desplegar el modelo en `green`, correr Smoke Test y hacer Canary / Swap

```bash
ENDPOINT="fraud-endpoint-gb-02"
MODEL_VERSION="2"

# 1. Crear endpoint (si no existe)
az ml online-endpoint create --file azureml/endpoint.yml --name "$ENDPOINT"

# 2. Crear o actualizar deployment green con 0% de tráfico inicial
az ml online-deployment create \
  --file azureml/deployment-green.yml \
  --endpoint-name "$ENDPOINT" \
  --set model="azureml:fraud-detector:$MODEL_VERSION"

# 3. Smoke test directo contra green antes de mover tráfico
SCORING_URI=$(az ml online-endpoint show --name "$ENDPOINT" --query scoring_uri -o tsv)
API_KEY=$(az ml online-endpoint get-credentials --name "$ENDPOINT" --query primaryKey -o tsv)

curl -sS -X POST "$SCORING_URI" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "azureml-model-deployment: green" \
  -d '{"data":[{"amount":4800.0,"hour_of_day":3,"distance_from_home_km":320.0,"tx_count_last_1h":6,"avg_amount_30d":120.0,"account_age_days":25,"is_international":1,"card_present":0,"merchant_category":"crypto_exchange","channel":"online"}]}'

# 4. Canary (10% green / 90% blue)
az ml online-endpoint update --name "$ENDPOINT" --traffic "green=10 blue=90"

# 5. Swap completo (100% green / 0% blue)
az ml online-endpoint update --name "$ENDPOINT" --traffic "green=100 blue=0"
```

### Paso 4.6: Configurar GitHub Secrets desde consola para activar `CT` y `CD`

Con [GitHub CLI (`gh`)](https://cli.github.com/) y `az` en la misma terminal:

```bash
# 1. Crear Service Principal en Azure y guardar su JSON en variable
SP_JSON=$(az ad sp create-for-rbac \
  --name "sp-fraud-mlops-github" \
  --role contributor \
  --scopes /subscriptions/181cfad1-27ea-4cda-a249-4acb86103ae2/resourceGroups/softka-demo \
  --sdk-auth)

# 2. Cargar Secrets y Variable en GitHub Actions
gh secret set AZURE_CREDENTIALS --body "$SP_JSON"
gh secret set AZURE_SUBSCRIPTION_ID --body "181cfad1-27ea-4cda-a249-4acb86103ae2"
gh secret set AZURE_RESOURCE_GROUP --body "softka-demo"
gh secret set AZURE_ML_WORKSPACE --body "azure-ml-mlops"
gh variable set AZURE_ML_ENDPOINT_NAME --body "fraud-endpoint-gb-02"

# 3. Disparar CT (Continuous Training) manualmente desde consola
gh workflow run ct-train-model.yml -f dataset_version=v2 -f min_pr_auc=0.65 -f register_schedule=true

# 4. O disparar solo CD de modelos manualmente
gh workflow run cd-deploy-model.yml -f target_deployment=green -f canary_percent=10 -f auto_promote_100=true
```
