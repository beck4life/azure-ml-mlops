# Comparativa: `GUIA_AZURE_STUDIO_WEB.md` vs. Ejecución Real (Bitácora)

Este documento recrea la estructura de [GUIA_AZURE_STUDIO_WEB.md](../GUIA_AZURE_STUDIO_WEB.md) comparándola paso a paso con lo que realmente ocurrió durante la ejecución en Azure Portal y Azure ML Studio.

**Leyenda de estados:**
- `[IGUAL]` — Se ejecutó exactamente como indicaba la guía.
- `[CAMBIÓ]` — El paso existía en la guía, pero en la práctica requirió ajustes.
- `[FALTABA EN LA GUÍA]` — Paso o consideración necesaria que no estaba documentada en la guía original.
- `[PENDIENTE]` — Paso de la guía que aún no se ha ejecutado (con notas preventivas basadas en lo aprendido).

---

## Resumen rápido de diferencias

| Paso | Estado | Qué cambió o qué faltaba respecto a la guía original |
| :--- | :--- | :--- |
| **Paso 1: Workspace** | `[CAMBIÓ]` + `[FALTABA EN LA GUÍA]` | Se usó el RG existente `softka-demo` y nombre `azure-ml-mlops`. Faltaba documentar el error de permisos `Microsoft.KeyVault/vaults/accessPolicies/write` y su solución en IAM (`Key Vault Contributor` + `Vault access policy`). |
| **Paso 2: Compute Cluster** | `[CAMBIÓ]` | `Standard_DS2_v2` no estaba disponible; se usó **`Standard_D2as_v4`** (2 cores, 8 GB RAM, $0.10/hr) y se actualizaron los archivos del proyecto. |
| **Paso 3: Entrenar `v1`** | `[CAMBIÓ]` + `[FALTABA EN LA GUÍA]` | La guía asumía que el job ya se había lanzado por CLI (`az ml job create`). Faltaba el paso a paso 100% visual: crear Custom Environment (`fraud-ml-env`), cambiar a pestaña `All jobs` → `+ Create job`, elegir `Run a custom training script`, subir `ml/src`, usar `PYTHONPATH=.:./src` en una sola línea y usar `Edit and submit` ante errores de formato. |
| **Paso 4: Model Registry** | `[PENDIENTE]` | Sin cambios esperados; la salida del job estará en `outputs/promoted_model`. |
| **Paso 5: Online Endpoint `blue`** | `[PENDIENTE]` + `[CAMBIÓ]` | La VM será **`Standard_D2as_v4`** (no `Standard_DS2_v2`) y ya podrás reutilizar `fraud-ml-env` creado en el Paso 3. |
| **Paso 6: Conectar app (`.env`)** | `[PENDIENTE]` | Sin cambios esperados. |
| **Paso 7: Ciclo `v1 → v2`** | `[PENDIENTE]` + `[CAMBIÓ]` | Para lanzar `v2` desde la web: usar **`Edit and submit`** sobre el job `v1`, cambiar `--dataset-version=v1` por `--dataset-version=v2`, y usar **`Standard_D2as_v4`** en `green`. |
| **Paso 8: Eliminar endpoint** | `[PENDIENTE]` | Sin cambios esperados. |

---

## Detalle paso a paso

### Paso 1: Crear el Workspace en Azure Portal

- **Guía original (`[IGUAL]` en flujo base):**
  - Entrar a `portal.azure.com` → **Azure Machine Learning → Create → New workspace** → **Review + create → Create** → **Launch studio**.
- **Cambios realizados (`[CAMBIÓ]`):**
  - En lugar de crear `rg-fraud-mlops-poc` / `mlw-fraud-mlops-poc`, se desplegó en el Resource Group **`softka-demo`** con el Workspace **`azure-ml-mlops`**.
- **Lo que faltaba en la guía (`[FALTABA EN LA GUÍA]`):**
  - Si el despliegue falla con `DeploymentFailed / ResourceDeploymentFailure`, el error real está en **Activity log / Operation details**.
  - En nuestro caso falló por `Unauthorized` en `Microsoft.KeyVault/vaults/accessPolicies/write`.
  - **Solución requerida:** abrir el Key Vault creado → **Access configuration** → asegurar **Vault access policy** → ir a **Access control (IAM)** → asignar **Key Vault Contributor** al `object id` del error → esperar ~1 minuto → reintentar la creación reutilizando los recursos ya creados. (Ver [TROUBLESHOOTING_WORKSPACE_KEYVAULT.md](../TROUBLESHOOTING_WORKSPACE_KEYVAULT.md)).

---

### Paso 2: Crear el Compute Cluster en Azure ML Studio

- **Guía original (`[IGUAL]` en configuración general):**
  - **Manage → Compute → Compute clusters → + New**.
  - **Tier:** `Dedicated`, **Compute name:** `cpu-cluster`, **Min nodes:** `0`, **Max nodes:** `2`.
- **Cambios realizados (`[CAMBIÓ]`):**
  - **Guía original:** `Virtual machine size: Standard_DS2_v2`.
  - **Ejecución real:** `Standard_DS2_v2` no estaba disponible en la región/suscripción. Se seleccionó **`Standard_D2as_v4`** (2 cores, 8 GB RAM, 16 GB storage, $0.10/hr).
- **Nota adicional (`[FALTABA EN LA GUÍA]`):**
  - Conviene mencionar qué hacer si el tamaño de VM sugerido no aparece en la cuota de la región (elegir un equivalente moderno de 2 vCPUs como `Standard_D2as_v4` o `Standard_E2ds_v4`).

---

### Paso 3: Entrenar y auditar el modelo `v1` en Jobs / Pipelines

- **Por qué no coincidió directamente con la guía (`[CAMBIÓ]`):**
  - La guía daba por hecho que el usuario ya había lanzado el pipeline desde consola (`az ml job create --file azureml/pipeline.yml --set inputs.dataset_version=v1`) y empezaba directamente abriendo **Assets → Jobs → `fraud-detection-mlops`**.
  - Al hacerlo **100% desde la web sin terminal**, el experimento no existía y hubo que ejecutar varios pasos previos que no estaban en la guía.

- **Pasos adicionales que faltaban en la guía (`[FALTABA EN LA GUÍA]`):**
  1. **Crear el Custom Environment (`fraud-ml-env`):**
     - **Assets → Environments → Custom environments → + Create**.
     - Cambiar **Select environment source** a **`Use existing docker image with optional conda file`** (por defecto viene en *Start from existing environment*).
     - Imagen base: `mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04:latest`.
     - Cargar el contenido de `azureml/conda.yml` (verificar que el archivo no esté vacío).
     - Al crearlo, Azure lanza automáticamente el job `prepare_image` para construir la imagen Docker (no confundirlo con el job de entrenamiento).
  2. **Ubicar el botón de crear Job:**
     - En **Assets → Jobs**, cambiar de la pestaña *All experiments* a **`All jobs`** para ver el botón azul **`+ Create job`**.
  3. **Completar el wizard `Submit a training job`:**
     - **1. Training method:** seleccionar **`Run a custom training script`** → **Start configuring job** (por defecto viene marcado *Train automatically*).
     - **2. Basic settings:** `Job name: fraud-detection-training-v1`, `Experiment name: Create new` → `fraud-detection-mlops`.
     - **3. Training script:** **Browse → Upload folder** → `azure-ml-mlops/ml/src`.
     - **Command (en una sola línea para evitar `exit code 127` por saltos de línea):**
       ```bash
       PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version=v1 --n-samples=3000 --min-pr-auc=0.65 --registry-dir=./tmp_registry --output-model-dir=./outputs/promoted_model
       ```
       *(Se usó `PYTHONPATH=.:./src` para que funcione sin importar si el navegador sube `fraud_ml/` en la raíz o dentro de `src/`).*
     - **4. Compute:** `Compute cluster` → `cpu-cluster`.
     - **5. Environment:** pestaña *Custom environments* → `fraud-ml-env:1`.
     - **6. Review:** hacer clic en **`Submit training job`**.
  4. **Reenviar un job fallido sin empezar de cero:**
     - Si el job falla (por ejemplo, por un salto de línea al pegar el comando), usar el botón **`Edit and submit`** en la barra superior del job.
  5. **Diferencia al revisar la vista del job:**
     - Al lanzarlo como *Command job* (en lugar de *Pipeline job* desde `pipeline.yml`), no hay vista gráfica de nodos (`train_and_register`); entras directamente a las pestañas **Metrics** y **Outputs + logs → `outputs/promoted_model`** del propio job.

- **Registro del modelo (`[PENDIENTE]` — igual que la guía):**
  - Clic en **+ Register model** → `Unspecified type (custom_model)` → seleccionar salida `outputs/promoted_model` → Name `fraud-detector`, Version `1`.

---

### Paso 4: Verificar el Model Registry `[PENDIENTE]`

- **Guía original:** **Assets → Models → `fraud-detector`** → confirmar Versión `1` con `model.joblib` y `metadata.json`.
- **Diferencias esperadas:** Ninguna.

---

### Paso 5: Crear el Managed Online Endpoint (`blue` = `v1`) `[PENDIENTE]`

- **Guía original:** **Assets → Endpoints → Real-time endpoints → + Create** (`fraud-detection-endpoint`, `blue`, `fraud-detector:1`, `score.py`, `Traffic: 100%`, prueba en pestaña **Test**).
- **Ajustes a tener en cuenta (`[CAMBIÓ]`):**
  - **Virtual machine:** usar **`Standard_D2as_v4`** (ya actualizada en la guía) en lugar de `Standard_DS2_v2`.
  - **Environment:** ya no necesitas crearlo de cero; selecciona directamente el Custom Environment **`fraud-ml-env:1`** que creaste en el Paso 3.

---

### Paso 6: Conectar tu aplicación del servidor desde *Consume* `[PENDIENTE]`

- **Guía original:** copiar **REST endpoint** y **Primary key** de la pestaña **Consume**, pegarlos en `.env` con `PREDICTOR_BACKEND=azureml` y reiniciar el backend (`docker compose up -d backend`).
- **Diferencias esperadas:** Ninguna.

---

### Paso 7: Completar el ciclo MLOps `v1 → v2` (Blue/Green Swap) `[PENDIENTE]`

- **Guía original:** relanzar con `dataset_version=v2`, registrar versión `2`, crear deployment `green` (`0%` tráfico inicial) y cambiar tráfico `blue: 0%` / `green: 100%`.
- **Ajustes para el flujo 100% web (`[CAMBIÓ]`):**
  - En lugar de **Jobs → Resubmit** cambiando un input de pipeline, abre tu job completado `v1`, haz clic en **`Edit and submit`** y cambia en el comando `--dataset-version=v1` por **`--dataset-version=v2`**.
  - En el deployment `green`, usa **`Standard_D2as_v4`** y reutiliza **`fraud-ml-env:1`**.

---

### Paso 8: Eliminar el endpoint al finalizar el PoC `[PENDIENTE]`

- **Guía original:** eliminar `fraud-detection-endpoint` en **Assets → Endpoints** para evitar cargos por horas de cómputo.
- **Nota adicional (`[FALTABA EN LA GUÍA]`):** el `cpu-cluster` tiene `Minimum nodes: 0`, por lo que no cobra en reposo; el recurso que sí cobra por hora mientras esté activo es el **Managed Online Endpoint**.
