# 03 — Pruebas del Endpoint y validación en Postman

Una vez creado **`fraud-endpoint-gb-02`**, validamos el funcionamiento real de la API antes de conectarla a nuestra aplicación.

---

## 1. Dos dudas/errores aclarados durante las pruebas

### A) Abrir la URL `/score` en el navegador devuelve *"endpoint does not exist"*
- **Por qué ocurre:**
  1. Mientras el endpoint o su deployment `blue` siguen en estado `Creating` / `Updating`, la ruta aún no está publicada en el enrutador de Azure.
  2. Aunque ya esté en `Succeeded`, el endpoint `/score` **solo acepta `POST`** con body JSON y header `Authorization: Bearer <Primary key>`. Un navegador hace un `GET` sin autenticación.

### B) `key_auth_bad_header_forbidden` en Postman
- **Qué significa:** Es una **buena señal** — confirma que el endpoint ya está vivo y respondiendo, pero rechazó la petición porque faltaba (o estaba mal formado) el token `Bearer` en `Authorization`.

---

## 2. Dónde conseguir las credenciales en Azure ML Studio
Para consumir el modelo el proyecto solo necesita **2 datos** (no requiere Service Principal ni Tenant ID):

1. En **Azure ML Studio** → **Assets → Endpoints** → abrir **`fraud-endpoint-gb-02`**.
2. Ir a la pestaña **Consume**.
3. Copiar:
   - **REST endpoint:** `https://fraud-endpoint-gb-02.westus2.inference.ml.azure.com/score`
   - **Primary key** *(ícono de copiar a la derecha del campo oculto `••••••`)*.

---

## 3. Configuración exacta en Postman

- **Method:** `POST`
- **URL:** `https://fraud-endpoint-gb-02.westus2.inference.ml.azure.com/score`
- **Authorization:**
  - **Type:** `Bearer Token`
  - **Token:** `<tu Primary key>` *(sin escribir la palabra `Bearer`; Postman la añade automáticamente)*
- **Headers:**
  - `Content-Type: application/json`
- **Body (`raw` → `JSON`):**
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

---

## 4. Respuesta obtenida (`200 OK`)

```json
"{\"predictions\": [1.0], \"model_version\": \"v1\"}"
```

- **`predictions: [1.0]`**: probabilidad ~100% de fraude para la transacción de prueba de alto riesgo ($4,800, 3 AM, 320 km de casa, 6 transacciones en 1 hora, internacional, sin tarjeta presente, `crypto_exchange`).
- **`model_version: "v1"`**: confirma que `score.py` cargó correctamente `fraud-detector:1` y leyó su `metadata.json`.

---

Anterior: [02 — Despliegue del Endpoint](./02-despliegue-online-endpoint-y-errores.md) · Siguiente: [04 — Conexión con FastAPI y React](./04-conexion-app-fastapi-react.md)
