# Bitácora — Fase 2: Métricas MLflow, Online Endpoint y Conexión con la App

Esta subcarpeta documenta de forma ordenada y fácil de seguir todo lo realizado desde que el entrenamiento de `v1` terminó en `Completed` hasta dejar la aplicación **FastAPI + React** haciendo predicciones en tiempo real contra **Azure ML**.

---

## Mapa del recorrido

```text
Job v1 Completed (Metrics vacío)
   │
   ▼
[01] Habilitar MLflow (azureml-mlflow) + Registrar fraud-detector:1
   │
   ▼
[02] Crear Managed Online Endpoint (fraud-endpoint-gb-02 / blue)
     └─ Resolución de 3 errores reales de Azure (nombre, providers, registro roto)
   │
   ▼
[03] Probar el Endpoint con Postman (Primary key + JSON → v1)
   │
   ▼
[04] Conectar Backend FastAPI + Frontend React (.env + prueba end-to-end)
   │
   ▼
Siguiente paso → Fase 3: Ciclo MLOps v1 → v2 (Blue/Green Swap) y limpieza
```

---

## Índice de documentos

| # | Archivo | Qué cubre | Estado |
| :-: | :--- | :--- | :---: |
| 1 | [01-habilitar-metricas-mlflow-y-registro.md](./01-habilitar-metricas-mlflow-y-registro.md) | Por qué *Metrics* salió vacío, actualización a `mlflow-skinny` + `azureml-mlflow`, entorno `fraud-ml-env-v2`, lectura de las 5 métricas y registro de `fraud-detector:1`. | Completado |
| 2 | [02-despliegue-online-endpoint-y-errores.md](./02-despliegue-online-endpoint-y-errores.md) | Creación del Managed Online Endpoint (`blue`), archivo `score.py` y solución de los 3 errores de Azure (`BadRequest`, `SubscriptionNotRegistered`, endpoint previo fallido). | Completado |
| 3 | [03-pruebas-endpoint-y-postman.md](./03-pruebas-endpoint-y-postman.md) | Por qué falla el navegador en `/score`, solución de `key_auth_bad_header_forbidden`, obtención de la Primary key y prueba exitosa en Postman. | Completado |
| 4 | [04-conexion-app-fastapi-react.md](./04-conexion-app-fastapi-react.md) | Configuración de `.env` (y corrección del `401` por `.env.example`), arranque local en puertos libres (`8010` / `5174`) y verificación en el dashboard web. | Completado |
| 5 | [05-automatizacion-pipelines-ct-cd.md](./05-automatizacion-pipelines-ct-cd.md) | Desacople CI/CT/CD (`ct-train-model.yml`, `cd-deploy-model.yml`), envío del pipeline `strong_leaf_1gmjnj3qkv` y registro del Schedule semanal `fraud-detection-weekly-retrain`. | Completado |

---

## Resumen de recursos activos en este punto

| Recurso | Valor actual |
| :--- | :--- |
| **Entorno Custom** | `fraud-ml-env-v2` (`mlflow-skinny` + `azureml-mlflow`) |
| **Modelo registrado** | `fraud-detector` — Versión `1` (`outputs/promoted_model`) |
| **Online Endpoint** | `fraud-endpoint-gb-02` (región `westus2`) |
| **URL de inferencia** | `https://fraud-endpoint-gb-02.westus2.inference.ml.azure.com/score` |
| **Deployment activo** | `blue` (`Standard_D2as_v4`, 1 instancia, 100% tráfico) |
| **App local** | Backend `http://localhost:8010` · Frontend `http://localhost:5174` |

> **Nota de costos:** El Managed Online Endpoint factura por hora mientras exista. Al finalizar las pruebas del Paso 7 (`v2` + Blue/Green Swap), recuerda eliminarlo (Paso 8).
