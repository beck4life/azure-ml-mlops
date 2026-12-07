# Guía Didáctica: ¿Qué pasa realmente cuando ejecutas el comando de entrenamiento?

Esta guía desmenuza al detalle el siguiente comando que ejecutamos en Azure ML Studio:

```bash
PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version v1 --output-model-dir ./outputs/promoted_model
```

El objetivo es entender **qué significa cada palabra y símbolo**, **quién lo ejecuta realmente**, **dónde ocurre todo**, **por qué está escrito así** y **qué produce al final**.

---

## 1. Vista rápida: los 4 bloques del comando

```text
PYTHONPATH=.:./src        python -m fraud_ml.train       --dataset-version v1          --output-model-dir ./outputs/promoted_model
└───────┬────────┘        └──────────┬───────────┘       └─────────┬────────┘          └────────────────────┬────────────────────┘
   1. Dónde buscar          2. Qué programa ejecutar        3. Con qué datos               4. Dónde guardar el modelo para Azure
      tu código                (módulo Python)                 entrenar                       (carpeta especial persistente)
```

---

## 2. ¿Quién y dónde lo ejecuta realmente?

Cuando haces clic en **Submit** en Azure ML Studio, el comando **no corre en tu computadora**. Ocurre toda esta cadena en la nube de Azure:

```mermaid
flowchart TD
    A["Tu navegador (Azure ML Studio)"] -->|"Envía el Job + sube carpeta ml/src"| B["Azure ML Workspace (azure-ml-mlops)"]
    B -->|"Enciende 1 nodo (0 -> 1)"| C["Compute Cluster: cpu-cluster (VM Linux Standard_D2as_v4)"]
    C -->|"Descarga imagen Docker"| D["Contenedor Docker (Environment: fraud-ml-env)"]
    D -->|"Monta tu código en la carpeta actual (.)"| E["Shell Linux: /bin/bash"]
    E -->|"Ejecuta tu comando"| F["Python 3.12 (entorno Conda fraud-mlops-env)"]
    F -->|"Corre main() en ml/src/fraud_ml/train.py"| G["Entrena, valida y guarda en ./outputs/promoted_model"]
    G -->|"Azure sincroniza ./outputs/ antes de apagar"| H["Storage del Workspace (pestaña Outputs + logs)"]
    H -->|"El nodo se apaga tras inactividad (1 -> 0)"| I["VM apagada ($0/hr en reposo)"]
```

### En palabras simples:
1. **¿Quién lee tu comando?** Un intérprete de comandos de Linux llamado **`/bin/bash`** que corre dentro de un contenedor Docker.
2. **¿Dónde está ese contenedor?** Dentro de una máquina virtual Linux temporal (`Standard_D2as_v4`) encendida por tu **`cpu-cluster`**.
3. **¿De dónde salió el código?** Cuando subiste la carpeta `ml/src` en el asistente del Job, Azure la guardó en su Storage y luego la **copió dentro del contenedor** en el directorio de trabajo actual (llamado `.`).
4. **¿Qué Python se usa?** El **Python 3.12** con `scikit-learn`, `pandas`, `numpy`, `joblib` y `mlflow` que se instaló cuando Azure construyó la imagen de **`fraud-ml-env`** usando `conda.yml`.

---

## 3. Desglose pieza por pieza (Qué, Por qué y Para qué)

### Bloque 1: `PYTHONPATH=.:./src`

| Elemento | Significado |
| :--- | :--- |
| `PYTHONPATH` | Variable de entorno de Python que le dice en qué carpetas buscar paquetes cuando encuentra un `import ...`. |
| `=` | En Bash, escribir `VARIABLE=valor comando` asigna esa variable **solo para ese comando** (no afecta al resto del sistema). |
| `.` | El **directorio actual** donde Bash inicia la ejecución (la raíz de tu código subido). |
| `:` | Separador de rutas en Linux (significa *"busca en la primera ruta y, si no está ahí, busca en la segunda"*). |
| `./src` | Una subcarpeta `src` dentro del directorio actual. |

**¿Por qué era necesario poner `.:./src` y no omitirlo?**
- Dentro de `train.py` existen imports absolutos como `from fraud_ml.config import ...` y `from fraud_ml.registry import ...`.
- Cuando subes una carpeta desde el navegador web (*Upload folder*), dependiendo del navegador y del punto de selección, la carpeta `fraud_ml/` puede quedar en `./fraud_ml/` o en `./src/fraud_ml/`.
- Con `PYTHONPATH=.:./src`, Python encuentra el paquete `fraud_ml` **en cualquiera de los dos casos**, evitando el típico error `ModuleNotFoundError: No module named 'fraud_ml'`.

---

### Bloque 2: `python -m fraud_ml.train`

| Elemento | Significado |
| :--- | :--- |
| `python` | Lanza el intérprete de Python del entorno Conda activo dentro del contenedor. |
| `-m` | Significa *"run library module as a script"* (ejecuta un módulo perteneciente a un paquete). |
| `fraud_ml.train` | Le dice a Python: busca el paquete `fraud_ml` y ejecuta el archivo `train.py` que está adentro (`fraud_ml/train.py`). |

**¿Por qué usar `python -m fraud_ml.train` en lugar de `python fraud_ml/train.py`?**
- Al usar `-m`, Python reconoce `fraud_ml` como un **paquete estructurado** y resuelve correctamente los imports entre hermanos (`fraud_ml.config`, `fraud_ml.data_generator`, `fraud_ml.validation`, `fraud_ml.registry`).
- Al ejecutarlo así, Python entra en el bloque final de [train.py](../../ml/src/fraud_ml/train.py#L227-L228):
  ```python
  if __name__ == "__main__":
      main()
  ```

---

### Bloque 3: `--dataset-version v1`

| Elemento | Significado |
| :--- | :--- |
| `--dataset-version` | Argumento de línea de comandos definido con `argparse` en `train.py`. |
| `v1` | Valor elegido (el script solo acepta `v1` o `v2`). |

**¿Para qué sirve tener `v1` y `v2`?**
En [data_generator.py](../../ml/src/fraud_ml/data_generator.py), este proyecto simula un escenario real de MLOps donde el comportamiento de los usuarios cambia con el tiempo (*data drift*):
- **`v1` (baseline):** distribución inicial de transacciones (~5% fraude, montos y distancias base).
- **`v2` (con drift):** distribución desplazada (más transacciones online/internacionales, mayor frecuencia por hora y montos más altos, simulando que pasaron meses en producción y toca reentrenar el modelo).

---

### Bloque 4: `--output-model-dir ./outputs/promoted_model`

| Elemento | Significado |
| :--- | :--- |
| `--output-model-dir` | Argumento opcional de `train.py` que indica dónde copiar los archivos finales del modelo ganador. |
| `./outputs/` | **Carpeta especial reservada por Azure ML.** |
| `promoted_model` | Subcarpeta donde quedarán `model.joblib` y `metadata.json`. |

**¿Por qué TIENE que estar dentro de `./outputs/`?**
- El disco del contenedor Docker es **efímero**: cuando el job termina y el nodo de `cpu-cluster` se apaga, **todo lo que estaba en el disco del contenedor se borra**.
- Sin embargo, Azure ML vigila específicamente la carpeta `./outputs/`: al terminar el job, **sube automáticamente todo su contenido al Storage del Workspace** y te lo muestra en la pestaña **Outputs + logs**.
- Sin `--output-model-dir ./outputs/promoted_model`, el entrenamiento correría y daría métricas, pero **no tendrías los archivos guardados en Azure** para registrar el modelo con **+ Register model**.

---

### Bloque 5 (Oculto): Los parámetros por defecto que NO escribimos

Aunque no los escribimos en el comando corto, `train.py` y `config.py` los aplican automáticamente:

| Parámetro implícito | Valor por defecto | Dónde está definido | Qué controla |
| :--- | :--- | :--- | :--- |
| `--n-samples` | `3000` | `train.py` | Cantidad de transacciones sintéticas a generar. |
| `--min-pr-auc` | `0.65` | `config.py` (`DEFAULT_MIN_PR_AUC`) | Umbral mínimo del **Quality Gate** para aprobar el modelo. |
| `--registry-dir` | `artifacts/registry` | `config.py` (`DEFAULT_REGISTRY_DIR`) | Registro local temporal dentro del contenedor donde se guarda la versión antes de copiarla a `./outputs/promoted_model`. |

---

## 4. Qué pasa dentro de `train.py` paso a paso

Una vez que `main()` recibe los argumentos, ejecuta `run_training_pipeline()` en **6 etapas**:

```text
[1. Datos]        generate_fraud_dataset(n_samples=3000, dataset_version="v1", seed=42)
                       │
                       ▼
[2. Validación]   validate_fraud_dataframe(df)
                  Verifica columnas obligatorias, tipos, rangos y categorías permitidas.
                       │
                       ▼
[3. Split +       train_test_split(75% train / 25% test, stratify=y)
    Entreno]      Compiten 2 pipelines (StandardScaler + OneHotEncoder + Clasificador):
                    • Candidato A: LogisticRegression (class_weight="balanced")
                    • Candidato B: HistGradientBoostingClassifier
                       │
                       ▼
[4. Evaluación    Calcula PR-AUC, ROC-AUC, Precision, Recall y F1 sobre el 25% test.
    + MLflow]     Elige el ganador por mayor PR-AUC y envía las métricas a Azure ML (MLflow).
                       │
                       ▼
[5. Quality Gate] ¿PR-AUC del ganador >= 0.65?
                    • NO -> Lanza QualityGateError (el job falla intencionalmente).
                    • SÍ -> Continúa a promoción.
                       │
                       ▼
[6. Exportación]  Calcula cuantiles de entrenamiento (reference_stats para drift/PSI).
                  Guarda en ./outputs/promoted_model/:
                    ├── model.joblib   (pipeline entrenado listo para predecir)
                    └── metadata.json  (versión, algoritmo, métricas y stats PSI)
```

Al terminar, imprime una línea resumen en los logs (por ejemplo):
```text
Promoted v1 (logistic_regression, dataset=v1) PR-AUC=0.788 ROC-AUC=0.9116
```

---

## 5. Qué queda persistido cuando termina el Job

Aunque el contenedor se destruya y la VM de `cpu-cluster` se apague a 0 nodos, en tu **Azure ML Workspace** quedan guardadas 3 cosas de forma permanente:

1. **Métricas en MLflow** → visibles en **Jobs → tu run → Metrics** (`pr_auc`, `roc_auc`, `precision`, `recall`, `f1`).
2. **Logs de consola** → visibles en **Outputs + logs → `user_logs/std_log.txt`**.
3. **Artefactos del modelo** → visibles en **Outputs + logs → `outputs/promoted_model/`** (`model.joblib` y `metadata.json`), listos para registrarse en **Assets → Models** y desplegarse luego en un **Managed Online Endpoint**.

---

## 6. Errores comunes y cómo leerlos

| Error observado | Qué ocurrió realmente | Cómo se resuelve |
| :--- | :--- | :--- |
| `/bin/bash: line 1: --registry-dir=...: No such file or directory` (`exit code 127`) | Hubo un **salto de línea** al pegar el comando. Bash ejecutó la primera parte como un comando y trató los argumentos sobrantes de la línea siguiente como si fueran el nombre de un programa. | Pegar el comando en **una sola línea** (o separar líneas explícitamente con `\` al final) copiándolo desde un archivo en el editor, no desde una terminal con ajuste de ancho. |
| `ModuleNotFoundError: No module named 'fraud_ml'` | Python no encontró el paquete `fraud_ml` porque faltó `PYTHONPATH` o se subió una carpeta incorrecta. | Asegurar `PYTHONPATH=.:./src` y verificar que se subió la carpeta `ml/src`. |
| `QualityGateError: best PR-AUC=... < 0.65` | El modelo entrenó, pero su rendimiento no alcanzó el mínimo exigido para producción. | Revisar los datos, el umbral `--min-pr-auc` o los hiperparámetros del modelo. |
