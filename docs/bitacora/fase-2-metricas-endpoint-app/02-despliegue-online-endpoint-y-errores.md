# 02 — Despliegue del Managed Online Endpoint y errores resueltos

Con `fraud-detector:1` registrado, pasamos al **Paso 5**: exponer el modelo como una API HTTPS en tiempo real mediante un **Managed Online Endpoint**.

---

## 1. Configuración objetivo del Endpoint (`blue`)

En **Assets → Endpoints → Real-time endpoints → + Create**:

| Campo | Valor utilizado |
| :--- | :--- |
| **Endpoint name** | `fraud-endpoint-gb-02` *(ver errores 1 y 3 abajo)* |
| **Compute type** | `Managed` |
| **Authentication type** | `Key-based authentication` |
| **Model** | `fraud-detector` — Versión `1` |
| **Deployment name** | `blue` |
| **Scoring script** | [`ml/src/fraud_ml/score.py`](../../../ml/src/fraud_ml/score.py) *(autocontenido: solo usa stdlib, `joblib` y `pandas`)* |
| **Environment** | Custom environment → **`fraud-ml-env-v2`** |
| **Virtual machine** | `Standard_D2as_v4` |
| **Instance count** | `1` |
| **Traffic** | `100%` para `blue` |

---

## 2. Los 3 errores reales encontrados y cómo se resolvieron

Durante la creación aparecieron 3 errores de Azure ARM/ML muy frecuentes en la primera configuración de una suscripción. Así se diagnosticaron y resolvieron:

### Error 1: Nombre de endpoint ya ocupado en la región (`BadRequest`)
- **Mensaje en Azure Portal (Deployments):**
  > `There already exists an endpoint with this name in the region. An endpoint's name must be unique per entire region...`
- **Causa:** Los nombres de endpoints generan una URL pública `<nombre>.westus2.inference.ml.azure.com` y deben ser únicos en **toda la región `westus2`** entre todas las cuentas de Azure. `fraud-detection-endpoint` ya estaba tomado.
- **Solución:** Usar un nombre único con prefijo/sufijo propio.

---

### Error 2: `SubscriptionNotRegistered` (`Resource provider [N/A]`)
- **Mensaje:**
  > `Resource provider [N/A] isn't registered with Subscription [N/A].`
- **Causa:** Al crear el primer Managed Online Endpoint en una suscripción nueva, Azure ML requiere registrados internamente dos proveedores que no vienen activos por defecto:
  - `Microsoft.Cdn`
  - `Microsoft.PolicyInsights`
- **Solución paso a paso en Azure Portal (`portal.azure.com`):**
  1. Ir a **Subscriptions** → clic en **`Azure subscription 1`**.
  2. En el menú izquierdo, sección **Settings** → **Resource providers**.
  3. Buscar `Microsoft.Cdn`, seleccionar la fila y clic en **Register**.
  4. Repetir lo mismo con `Microsoft.PolicyInsights`.
  5. Esperar 1–2 minutos y presionar **Refresh** hasta que ambos muestren estado **`Registered`**.

---

### Error 3: Endpoint previo en estado fallido (`has not been created successfully`)
- **Mensaje:**
  > `Specified endpoint [fraud-detection-endpoint-gb-v1] has not been created successfully. Please recreate the endpoint.`
- **Causa:** El intento fallido del Error 2 dejó un registro roto de `fraud-detection-endpoint-gb-v1` en estado `Failed`, y Azure no permite desplegar encima de un endpoint incompleto.
- **Solución:**
  1. Crear el endpoint con un nombre limpio y **neutral en versión** (sin `-v1`, ya que luego servirá tanto `blue`/v1 como `green`/v2):
     - **`fraud-endpoint-gb-02`**
  2. *(Opcional)* Eliminar `fraud-detection-endpoint-gb-v1` desde **Assets → Endpoints** para mantener el panel limpio.

---

## 3. Resultado
El endpoint **`fraud-endpoint-gb-02`** y su deployment **`blue`** pasaron a estado **`Succeeded`**, generando la URL:

```text
https://fraud-endpoint-gb-02.westus2.inference.ml.azure.com/score
```

---

Anterior: [01 — Métricas y registro](./01-habilitar-metricas-mlflow-y-registro.md) · Siguiente: [03 — Pruebas del endpoint y Postman](./03-pruebas-endpoint-y-postman.md)
