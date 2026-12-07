# 04 — Conexión de la App FastAPI + React con Azure ML

Con el endpoint verificado en Postman, ejecutamos el **Paso 6**: conectar el backend FastAPI y el frontend React del proyecto `azure-ml-mlops` al endpoint real de Azure ML.

---

## 1. Configuración de variables de entorno (`.env`)

El backend ([`backend/src/fraud_api/config.py`](../../../backend/src/fraud_api/config.py)) carga automáticamente `.env` mediante `pydantic-settings`.

Se creó `azure-ml-mlops/.env` *(ignorado por Git en `.gitignore`)* con:

```dotenv
PREDICTOR_BACKEND=azureml
REGISTRY_DIR=artifacts/registry
DB_PATH=artifacts/predictions.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

AZURE_ML_ENDPOINT_URI=https://fraud-endpoint-gb-02.westus2.inference.ml.azure.com/score
AZURE_ML_API_KEY=<tu Primary key>
AZURE_ML_DEPLOYMENT_NAME=
AZURE_ML_MODEL_VERSION_LABEL=azureml-endpoint
AZURE_ML_TIMEOUT_SECONDS=10.0

VITE_API_BASE_URL=http://localhost:8000
```

> **¿Por qué se deja `AZURE_ML_DEPLOYMENT_NAME` vacío?**
> Para que las reglas de tráfico del endpoint en Azure ML decidan el destino (`blue` hoy al 100%, y `green` en el Paso 7 al 100%) sin tocar código ni reiniciar el backend.

---

## 2. Arranque local (Opción A: sin Docker)

Al intentar levantar los servidores en los puertos por defecto (`8000` y `5173`), ambos (y también `8001`) estaban ocupados por otros procesos en el equipo. Para no interferir con ellos, levantamos `azure-ml-mlops` en puertos libres:

- **Backend FastAPI (`http://localhost:8010`):**
  ```bash
  PYTHONPATH=backend/src:ml/src CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174 \
    .venv/bin/uvicorn fraud_api.main:app --reload --port 8010
  ```
- **Frontend React / Vite (`http://localhost:5174`):**
  ```bash
  cd frontend && VITE_API_BASE_URL=http://localhost:8010 npm run dev -- --port 5174
  ```

---

## 3. Incidente detectado y resuelto (`401 Unauthorized`)

- **Síntoma:** Al hacer clic en **Evaluar transacción** desde `http://localhost:5174` no aparecían resultados; en los logs del backend figuraba `httpx.HTTPStatusError: 401 Unauthorized` al llamar a Azure ML.
- **Causa:** La Primary key se había pegado por error en `.env.example` (archivo plantilla versionado en Git), mientras que `.env` seguía teniendo el placeholder `<PEGA_AQUI_TU_PRIMARY_KEY>`.
- **Solución:**
  1. Se movió `AZURE_ML_API_KEY` de `.env.example` a `.env`.
  2. Se restauró `.env.example` con `git checkout -- .env.example` para evitar exponer secretos en Git.
  3. Se reinició el backend FastAPI en el puerto `8010` para recargar `.env`.

---

## 4. Verificación End-to-End exitosa

1. **Health check (`GET http://127.0.0.1:8010/api/v1/health`):**
   ```json
   {"status": "ok", "model_loaded": true, "predictor_backend": "azureml"}
   ```
2. **Predicción real (`POST http://127.0.0.1:8010/api/v1/fraud/predict`):**
   ```json
   {
     "fraud_probability": 1.0,
     "risk_level": "HIGH",
     "recommended_action": "BLOCK",
     "model_version": "v1",
     "predictor_backend": "azureml",
     "latency_ms": 492.01
   }
   ```
3. **Interfaz web (`http://localhost:5174`):** Al evaluar una transacción desde el navegador, el dashboard mostró correctamente la probabilidad de fraude, el nivel de riesgo, `azureml` y `v1`.

---

## Siguiente paso (Fase 3)
- **Paso 7:** Entrenar `v2` vía *Edit and submit* (`--dataset-version v2`), registrar `fraud-detector:2`, crear el deployment `green` y cambiar el tráfico de `blue (0%)` a `green (100%)`.
- **Paso 8:** Eliminar `fraud-endpoint-gb-02` al terminar las pruebas para detener los cargos por hora.

---

Anterior: [03 — Pruebas y Postman](./03-pruebas-endpoint-y-postman.md) · Volver al [Índice de la Fase 2](./README.md)
