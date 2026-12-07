# Comandos listos para copiar y pegar en Azure ML Studio

> **Tip:** Abre este archivo en tu editor y copia directamente desde aquí para evitar que la terminal inserte saltos de línea ocultos.

---

## 1. Command para entrenar modelo `v1` (Paso 3)

Pega esto en el campo **Command** del job (opción corta en una sola línea):

```bash
PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version v1 --output-model-dir ./outputs/promoted_model
```

*(O la misma versión en 3 líneas con `\`):*

```bash
PYTHONPATH=.:./src python -m fraud_ml.train \
  --dataset-version v1 \
  --output-model-dir ./outputs/promoted_model
```

---

## 2. Command para entrenar modelo `v2` (Paso 7)

Cuando vayas a entrenar `v2`, haz clic en **Edit and submit** sobre el job `v1` y pega esto en **Command**:

```bash
PYTHONPATH=.:./src python -m fraud_ml.train --dataset-version v2 --output-model-dir ./outputs/promoted_model
```

---

## 3. JSON de prueba para el Endpoint (Paso 5 - pestaña *Test*)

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
