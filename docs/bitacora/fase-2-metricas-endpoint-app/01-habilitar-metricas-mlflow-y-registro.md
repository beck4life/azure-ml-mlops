# 01 — Habilitar la pestaña *Metrics* (MLflow) y registrar `fraud-detector:1`

## 1. El problema detectado
Tras completar el Run 3 del entrenamiento (`fraud-detection-training-v1-run3`), el job quedó en estado **`Completed`**, pero al abrir la pestaña **Metrics** en Azure ML Studio aparecía **vacía**.

### ¿Por qué ocurrió?
- En Azure ML Jobs, la plataforma configura automáticamente `MLFLOW_TRACKING_URI` con el protocolo propietario `azureml://...`.
- Nuestro entorno original (`fraud-ml-env:1`) tenía instalado `mlflow`, pero **no tenía el plugin `azureml-mlflow`**.
- Sin ese plugin, `mlflow.log_metrics()` fallaba al no reconocer `azureml://`, y el bloque `try/except` de `train.py` silenciaba el error para no tumbar el entrenamiento.

---

## 2. Cambios aplicados en el repositorio
Para habilitar el envío de métricas a Azure ML sin conflictos de dependencias con `azureml-inference-server-http`:

1. **[`azureml/conda.yml`](../../../azureml/conda.yml)** y **[`ml/src/fraud_ml/azure_pipeline.py`](../../../ml/src/fraud_ml/azure_pipeline.py):**
   - Se reemplazó `mlflow>=2.16.0` por:
     - `mlflow-skinny`
     - `azureml-mlflow`
2. **[`ml/src/fraud_ml/train.py`](../../../ml/src/fraud_ml/train.py):**
   - Se envolvió el registro de métricas en `with mlflow.start_run():` y se añadió un mensaje de advertencia en logs en caso de fallo.
3. **Verificación local:** se ejecutó `pytest` y pasaron los 6 tests del proyecto.

---

## 3. Pasos ejecutados en Azure ML Studio

### 3.1. Crear el nuevo entorno `fraud-ml-env-v2`
1. En **Assets → Environments → Custom environments → + Create**:
   - Al intentar reusar `fraud-ml-env` desde `+ Create`, Azure exige un nombre nuevo *(para crear versión 2 sobre el mismo nombre se usa **Edit** desde dentro del entorno)*.
   - Para avanzar más rápido, creamos **`fraud-ml-env-v2`**.
2. **Environment source:** `Use existing docker image with optional conda file`.
   - **Docker image:** `mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest`
   - **Conda file:** el nuevo contenido de `azureml/conda.yml` con `mlflow-skinny` y `azureml-mlflow`.

### 3.2. Relanzar el entrenamiento `v1`
1. Abrimos el job anterior y clic en **Edit and submit**.
2. Volvimos a subir la carpeta `azure-ml-mlops/ml/src` *(para incluir el `train.py` actualizado)*.
3. En **Environment**, cambiamos de `fraud-ml-env:1` a **`fraud-ml-env-v2`**.
4. Clic en **Submit**.

---

## 4. Resultado: métricas visibles en *Metrics*
Al terminar en **`Completed`**, aparecieron las 5 tarjetas de evaluación del modelo ganador (`logistic_regression`) sobre el 25% de datos de prueba (750 transacciones):

| Métrica | Valor obtenido | Qué significa en detección de fraude |
| :--- | :---: | :--- |
| **`recall`** | `0.8495` (~85%) | De cada 100 fraudes reales, detecta 85 y se escapan 15. |
| **`precision`** | `0.61` (61%) | De cada 100 alertas de fraude, 61 son reales y 39 son falsas alarmas. |
| **`f1`** | `0.7101` (71%) | Equilibrio armónico entre `precision` y `recall`. |
| **`pr_auc`** | `0.788` (78.8%) | Métrica principal en datasets desbalanceados; superó con margen el Quality Gate (`>= 0.65`). |
| **`roc_auc`** | `0.9116` (91.2%) | Alta capacidad global para asignar mayor riesgo a fraudes que a transacciones legítimas. |

---

## 5. Registro del modelo (`fraud-detector` versión 1)
1. En **Outputs + logs** verificamos la carpeta `outputs/promoted_model` (con `model.joblib` y `metadata.json`).
2. En la barra superior del job hicimos clic en **+ Register model**:
   - **Model type:** `Unspecified type`
   - **Job output:** seleccionamos la **carpeta completa `promoted_model`** *(no un archivo individual, para registrar juntos `model.joblib` y `metadata.json`)*.
   - **Name:** `fraud-detector`
   - **Version:** `1`
3. Confirmamos que **`fraud-detector:1`** quedó visible en **Assets → Models**.

---

Siguiente: [02 — Despliegue del Managed Online Endpoint y errores resueltos](./02-despliegue-online-endpoint-y-errores.md)
