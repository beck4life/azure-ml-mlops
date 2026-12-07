# Glosario de Términos: Azure ML y MLOps (`azure-ml-mlops`)

Referencia rápida de los conceptos de **Azure**, **Azure Machine Learning** y **MLOps** utilizados en este proyecto, junto con la explicación detallada del comando de entrenamiento.

---

## 1. Infraestructura y Seguridad en Azure

- **Resource Group (RG):** Contenedor lógico en Azure donde se agrupan los recursos de un proyecto (por ejemplo `softka-demo`) para administrarlos, controlar permisos y eliminarlos juntos.
- **Azure ML Workspace:** Recurso central de Azure Machine Learning (`azure-ml-mlops`) que coordina experimentos, jobs, cómputo, entornos, modelos y endpoints. Depende automáticamente de Storage Account, Key Vault y Application Insights.
- **ARM (Azure Resource Manager):** Motor de despliegue de Azure. Cuando algo falla al crear un recurso suele mostrar un error genérico (`DeploymentFailed`); la causa real se revisa en **Activity log / Operation details**.
- **Azure Key Vault:** Bóveda segura donde Azure ML almacena credenciales, llaves de Storage, secretos de Container Registry y claves de conexión sin guardarlos en texto plano.
- **Control Plane (Azure RBAC) vs. Data Plane (Access Policy):**
  - **Control Plane (RBAC):** controla quién puede administrar la configuración del recurso (por ejemplo, el rol **Key Vault Contributor** habilita la acción `Microsoft.KeyVault/vaults/accessPolicies/write`).
  - **Data Plane (Vault access policy):** controla quién puede leer, escribir o borrar secretos dentro del Key Vault.

---

## 2. Cómputo, Entornos y Jobs en Azure ML Studio

- **Compute Cluster (`cpu-cluster`):** Grupo de máquinas virtuales administradas para ejecutar entrenamientos. Con `Minimum nodes: 0`, se apaga automáticamente cuando no hay jobs corriendo y no genera cobro en reposo.
- **Compute Instance:** Máquina virtual dedicada tipo estación de trabajo para abrir Notebooks o Terminal dentro de Studio (cobra por hora mientras esté encendida).
- **VM Size (`Standard_D2as_v4`):** Tamaño de máquina virtual (2 vCPUs, 8 GB RAM, 16 GB storage). Fue el reemplazo moderno y disponible de `Standard_DS2_v2`.
- **Environment (`fraud-ml-env`):** Imagen Docker + dependencias de Python (`conda.yml`) donde se ejecutan los jobs y endpoints. Puede ser **Curated** (preconstruido por Microsoft) o **Custom** (creado por nosotros).
- **`prepare_image`:** Job automático interno que lanza Azure ML la primera vez que creas un Custom Environment para construir y cachear su imagen Docker.
- **Experiment (`fraud-detection-mlops`):** Carpeta lógica que agrupa las distintas ejecuciones (*runs*) de un mismo problema de ML para comparar métricas. Se crea automáticamente al lanzar el primer job.
- **Command Job vs. Pipeline Job:**
  - **Command Job:** ejecuta un único comando/script en un Compute Cluster (como el que lanzamos desde *+ Create job → Run a custom training script*).
  - **Pipeline Job:** orquesta varios pasos/nodos conectados definidos en YAML (como `azureml/pipeline.yml`).
- **`Edit and submit`:** Botón en la vista de un job existente que permite clonar su configuración, ajustar parámetros o el comando y relanzarlo sin rehacer el asistente completo.
- **`./outputs/` (`Outputs + logs`):** Directorio especial en Azure ML. Cualquier archivo guardado dentro de `./outputs/` durante la ejecución de un job se sube automáticamente al almacenamiento del workspace para inspección y registro.

---

## 3. Modelos, Registro y Despliegue (Inferencia)

- **Model Registry (`Assets → Models`):** Catálogo versionado de modelos entrenados (`fraud-detector:1`, `fraud-detector:2`, etc.).
- **Artefactos del modelo:**
  - `model.joblib`: pipeline serializado de `scikit-learn` (preprocesador + clasificador) listo para predecir.
  - `metadata.json`: metadatos del entrenamiento (versión, algoritmo ganador, métricas y estadísticas de referencia para drift).
- **Managed Online Endpoint (`fraud-detection-endpoint`):** API HTTPS administrada por Azure ML para inferencia en tiempo real (`/score`), protegida con autenticación por clave (**Primary key**) o token.
- **`score.py`:** Script de entrada que ejecuta el endpoint al arrancar (`init()`) para cargar `model.joblib` y en cada petición HTTP (`run()`) para devolver las predicciones.
- **Deployment (`blue` / `green`) y Blue/Green Swap:** Estrategia de despliegue sin tiempo de inactividad. `blue` sirve la versión actual (`v1`) al 100% del tráfico mientras `green` levanta la nueva versión (`v2`) al 0%; una vez validada, se cambia el tráfico (`blue 0% → green 100%`) sin reiniciar el backend consumidor.
- **Pestaña `Consume`:** Sección del endpoint donde Azure entrega el **REST endpoint** y la **Primary key** que se configuran en `.env` (`PREDICTOR_BACKEND=azureml`).

---

## 4. Machine Learning y MLOps del Proyecto

- **`PYTHONPATH`:** Variable de entorno que indica a Python en qué rutas buscar módulos/paquetes al ejecutar `python -m ...`.
- **Preprocesamiento (`StandardScaler` + `OneHotEncoder`):** Transformaciones aplicadas antes del modelo: estandarización de variables numéricas y codificación binaria de variables categóricas, empaquetadas dentro del mismo `Pipeline` de `scikit-learn` para evitar *data leakage*.
- **Modelos candidatos:** Algoritmos que compiten en cada entrenamiento: **`LogisticRegression`** (modelo lineal con pesos balanceados) y **`HistGradientBoostingClassifier`** (árboles potenciados por gradiente).
- **Métricas de evaluación:**
  - **PR-AUC (Precision-Recall AUC):** Métrica principal en detección de fraude porque evalúa bien clases muy desbalanceadas (pocos fraudes frente a muchas transacciones legítimas).
  - **ROC-AUC:** Capacidad global del modelo para separar transacciones fraudulentas de legítimas.
  - **Precision:** De las transacciones marcadas como fraude, qué porcentaje realmente era fraude.
  - **Recall:** De todos los fraudes reales, qué porcentaje logró detectar el modelo.
  - **F1:** Media armónica entre *Precision* y *Recall*.
- **MLflow:** Librería de tracking integrada en Azure ML que registra automáticamente parámetros y métricas en la pestaña **Metrics** del job.
- **Quality Gate (`min_pr_auc = 0.65`):** Regla automática de calidad. Si el mejor modelo candidato no supera el umbral definido, el entrenamiento falla intencionalmente para evitar promover un modelo deficiente.
- **Data Drift y PSI (Population Stability Index):** El *data drift* ocurre cuando la distribución de los datos en producción cambia respecto a los datos de entrenamiento. El PSI mide ese cambio usando los cuantiles guardados en `metadata.json`.

---

## Anatomía del comando de entrenamiento

El comando:

```bash
PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version v1 --output-model-dir ./outputs/promoted_model
```

ejecuta el **pipeline completo de entrenamiento y validación del modelo de fraude** definido en [train.py](../../ml/src/fraud_ml/train.py).

### 1. Qué hace cada parte del comando

- **`PYTHONPATH=.:./src`**: le indica a Python dónde encontrar tu paquete `fraud_ml` (funciona tanto si quedó en `.` como en `./src`).
- **`python -m fraud_ml.train`**: ejecuta la función `main()` de `ml/src/fraud_ml/train.py`.
- **`--dataset-version v1`**: genera la versión `v1` del dataset de transacciones (`v2` cambia la distribución para simular la evolución del modelo).
- **`--output-model-dir ./outputs/promoted_model`**: guarda el modelo ganador dentro de `./outputs/`, que es la carpeta especial que Azure ML sube automáticamente a **Outputs + logs** para poder registrarlo.
- *(El resto usa defaults de [config.py](../../ml/src/fraud_ml/config.py): 3,000 muestras y un mínimo de `PR-AUC >= 0.65`).*

### 2. Qué ejecuta internamente `fraud_ml.train`

1. **Genera y valida datos:** crea 3,000 transacciones sintéticas y verifica que columnas, tipos y categorías cumplan el contrato de datos.
2. **Entrena 2 modelos candidatos:** divide en train/test (75%/25%), aplica `StandardScaler` + `OneHotEncoder` y entrena **`LogisticRegression`** y **`HistGradientBoostingClassifier`**.
3. **Evalúa y registra métricas en MLflow:** compara ambos por **`PR-AUC`**, elige el mejor y envía `pr_auc`, `roc_auc`, `precision`, `recall` y `f1` a la pestaña **Metrics** de Azure ML.
4. **Aplica el Quality Gate:** si el modelo ganador tiene `PR-AUC < 0.65`, falla intencionalmente el job para impedir que un modelo malo llegue a producción.
5. **Empaqueta los artefactos:** calcula estadísticas de referencia (cuantiles para detectar *data drift* por PSI) y guarda **`model.joblib`** (el modelo serializado) + **`metadata.json`** (versión, métricas y estadísticas) en `./outputs/promoted_model`.
