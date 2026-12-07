# Bitácora de Ejecución Real: Azure Portal y Azure ML Studio

Este documento registra cronológicamente todo lo que ejecutamos paso a paso para levantar el proyecto `azure-ml-mlops` en Azure Portal y Azure Machine Learning Studio, incluyendo los bloqueos encontrados y cómo los resolvimos.

---

## Paso 1: Creación del Workspace en Azure Portal

### Lo que hicimos
1. Ingresamos a [https://portal.azure.com](https://portal.azure.com) → **Azure Machine Learning → Create → New workspace**.
2. Configuramos el despliegue en el Resource Group **`softka-demo`** con el Workspace name **`azure-ml-mlops`**.
3. Al hacer clic en **Review + create → Create**, el despliegue falló con:
   ```text
   DeploymentFailed / ResourceDeploymentFailure
   The resource write operation failed to complete successfully, because it reached terminal provisioning state 'Failed'.
   ```

### Diagnóstico y solución
1. Revisamos el detalle real de la operación en **Activity log / Operation details** (`properties.statusMessage`), donde apareció la causa raíz:
   ```text
   Unauthorized: The client '<client-id>' with object id '<object-id>' does not have authorization to perform action 'Microsoft.KeyVault/vaults/accessPolicies/write' over '.../vaults/azuremlmlops1304993331/accessPolicies/add'
   ```
2. Como el Key Vault `azuremlmlops1304993331` ya había quedado creado dentro de `softka-demo`:
   - Abrimos el Key Vault → **Access configuration** y verificamos que **Permission model** estuviera en **Vault access policy**.
   - Fuimos a **Access control (IAM) → + Add → Add role assignment**, elegimos el rol **Key Vault Contributor** y lo asignamos al `object id` del servicio de Azure ML que apareció en el error.
   - Esperamos ~1 minuto para la propagación de permisos.
3. Volvimos a crear el **Azure Machine Learning Workspace** reutilizando el Key Vault y los recursos ya creados en `softka-demo`. El despliegue finalizó con éxito.
4. Documentamos este incidente en [TROUBLESHOOTING_WORKSPACE_KEYVAULT.md](../TROUBLESHOOTING_WORKSPACE_KEYVAULT.md).

---

## Paso 2: Creación del Compute Cluster en Azure ML Studio

### Lo que hicimos
1. Abrimos **Azure ML Studio** → **Manage → Compute → Compute clusters → + New**.
2. Configuramos **Virtual machine tier:** `Dedicated`, **Compute name:** `cpu-cluster`, **Minimum number of nodes:** `0`, **Maximum number of nodes:** `2`.
3. La VM sugerida originalmente (`Standard_DS2_v2`) **no aparecía disponible** en la región/suscripción. Las opciones disponibles eran `Standard_D2as_v4`, `D4as_v4`, `D8as_v4`, `E2ds_v4`, `E4ds_v4` y `E8ds_v4`.
4. Seleccionamos **`Standard_D2as_v4`** (2 cores, 8 GB RAM, 16 GB storage, $0.10/hr, cuota de 10 cores) por ser el reemplazo directo más moderno y económico.
5. Actualizamos `Standard_DS2_v2` → `Standard_D2as_v4` en las guías, el generador Python y los YAMLs del proyecto (`GUIA_AZURE_STUDIO_WEB.md`, `GUIA_CONSOLA_Y_SERVIDOR.md`, `azure_pipeline.py`, `deployment-blue.yml` y `deployment-green.yml`).

---

## Paso 3: Entrenamiento del modelo `v1` (100% desde el panel web)

### Contexto inicial
- Al entrar a **Assets → Jobs**, no existía ningún experimento `fraud-detection-mlops` (en Azure ML los experimentos se crean automáticamente al lanzar el primer job).
- En lugar de lanzar el pipeline desde terminal local (`az ml job create`) o crear una Compute Instance para usar la terminal de Notebooks, decidimos ejecutarlo **100% desde la interfaz web de Azure ML Studio**.

### 3.1. Creación del Custom Environment (`fraud-ml-env`)
1. Fuimos a **Assets → Environments → Custom environments → + Create**.
2. En **1. Settings**:
   - **Name:** `fraud-ml-env`
   - **Select environment source:** cambiamos de *Start from existing environment* a **`Use existing docker image with optional conda file`**.
3. En **2. Customize**:
   - Imagen base: `mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest`.
   - Detectamos que el archivo `conda.yml` que intentábamos seleccionar estaba vacío; lo corregimos cargando el contenido de `azureml/conda.yml` (Python 3.12 + `scikit-learn`, `pandas`, `numpy`, `joblib`, `mlflow`, `azureml-inference-server-http`).
4. Pasamos por **3. Tags** (vacío) → **4. Review → Create**.
5. Azure ML lanzó automáticamente un job de sistema llamado `prepare_image` para construir la imagen Docker del entorno.

### 3.2. Creación y envío del Command Job (`fraud-detection-training-v1`)
1. Entramos a **Assets → Jobs**. En la pestaña *All experiments* no aparece el botón de crear, así que cambiamos a la pestaña **`All jobs`** y hicimos clic en **`+ Create job`**.
2. En **1. Training method**: seleccionamos **`Run a custom training script`** → **Start configuring job**.
3. En **2. Basic settings**:
   - **Job name:** `fraud-detection-training-v1`
   - **Experiment name:** `Create new` → **`fraud-detection-mlops`**
4. En **3. Training script**:
   - **Upload code folder or files:** **Browse → Upload folder** → seleccionamos `azure-ml-mlops/ml/src`.
   - **Inputs / Outputs:** los dejamos vacíos (Azure sube automáticamente lo que se guarde en `./outputs/`).
   - **Command:** usamos `PYTHONPATH=.:./src python -m fraud_ml.train ... --output-model-dir ./outputs/promoted_model`.
5. En **4. Compute:** `Compute cluster` → **`cpu-cluster`**.
6. En **5. Environment:** pestaña **Custom environments** → **`fraud-ml-env:1`**.
7. En **6. Review:** hicimos clic en **`Submit training job`**.

### 3.3. Corrección de errores de salto de línea (Run 1 y Run 2 → Exit code 127)
1. **Run 1:** ejecutó correctamente el entorno y `train.py`, pero falló a los ~1m 19s con:
   ```text
   train.py: error: argument --registry-dir: expected one argument
   /bin/bash: line 1: ./tmp_registry: No such file or directory
   ```
   **Causa:** al pegar el comando largo en el cuadro de texto, se coló un salto de línea entre `--registry-dir` y `./tmp_registry`.
2. **Run 2:** usamos el botón **`Edit and submit`** en el job fallido y reenviamos con `=` en los flags. Esta vez el modelo **entrenó completo y pasó el Quality Gate**:
   ```text
   Promoted v1 (logistic_regression, dataset=v1) PR-AUC=0.788 ROC-AUC=0.9116
   /bin/bash: line 1: --registry-dir=./tmp_registry: No such file or directory
   ```
   **Causa raíz definitiva:** al copiar una línea larga desde la terminal, el ajuste de ancho (*wrap*) de la ventana insertó un salto de línea oculto justo antes de `--registry-dir=./tmp_registry`. Bash ejecutó el entrenamiento en la primera línea (sin `--output-model-dir`) y luego intentó correr `--registry-dir=./tmp_registry` como un segundo comando (exit code 127).

### 3.4. Simplificación del comando y Run 3 exitoso (`Completed`)
1. Revisamos [train.py](../../ml/src/fraud_ml/train.py) y [config.py](../../ml/src/fraud_ml/config.py) y confirmamos que `--n-samples 3000`, `--min-pr-auc 0.65` y `--registry-dir artifacts/registry` ya son valores por defecto.
2. Redujimos el comando a lo estrictamente necesario y creamos [COMANDOS_AZURE_ML_STUDIO.md](./COMANDOS_AZURE_ML_STUDIO.md) para copiarlo directamente desde el editor sin saltos de línea de terminal:
   ```bash
   PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version v1 --output-model-dir ./outputs/promoted_model
   ```
   *(El desglose detallado de qué hace cada parte del comando y cada etapa interna de `fraud_ml.train` está documentado en [GLOSARIO_TERMINOS_MLOPS_AZURE.md](./GLOSARIO_TERMINOS_MLOPS_AZURE.md#anatomia-del-comando-de-entrenamiento)).*
3. Ejecutamos el **Run 3** vía **`Edit and submit`** con ese comando corto. El job terminó en estado **`Completed`** en pocos segundos (porque la imagen de `fraud-ml-env` ya estaba cacheada y el nodo de `cpu-cluster` seguía activo del run anterior).

---

## Siguientes pasos pendientes (del flujo MLOps)
1. En el job **`Completed`**, revisar **Metrics** y confirmar en **Outputs + logs → `outputs/promoted_model`** que existen `model.joblib` y `metadata.json`.
2. Registrar el modelo como **`fraud-detector`** versión **`1`** (**+ Register model**).
3. Desplegar el Managed Online Endpoint **`fraud-detection-endpoint`** (deployment `blue`, reutilizando `fraud-ml-env` y `Standard_D2as_v4`).
4. Copiar **REST endpoint** y **Primary key** desde la pestaña **Consume** al `.env` del proyecto (`PREDICTOR_BACKEND=azureml`) y reiniciar el backend.
5. Completar el ciclo **`v1 → v2`** (nuevo run con `--dataset-version v2`, registrar versión `2`, deployment `green` y cambio de tráfico `0% → 100%`).
6. Eliminar el endpoint al finalizar las pruebas para evitar cargos por hora.
