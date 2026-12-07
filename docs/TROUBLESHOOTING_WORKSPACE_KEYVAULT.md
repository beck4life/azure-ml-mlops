# Troubleshooting: Error de permisos en Key Vault al crear Azure ML Workspace

## 1. Resumen del problema

Al intentar crear un **Azure Machine Learning Workspace** (`azure-ml-mlops`) en el Resource Group `softka-demo` desde el portal de Azure, el despliegue falló con un error genérico de ARM:

```text
The resource write operation failed to complete successfully, because it reached terminal provisioning state 'Failed'.
(Code: ResourceDeploymentFailure)
```

Este mensaje por sí solo no indica la causa raíz porque únicamente reporta que falló una de las operaciones internas del despliegue.

---

## 2. Qué sucedió (Causa raíz)

Al inspeccionar el detalle de la operación fallida (**Operation details** / **Activity log** → `properties.statusMessage`), apareció el error real:

```json
{
  "code": "Unauthorized",
  "message": "The client '<client-id>' with object id '<object-id>' does not have authorization to perform action 'Microsoft.KeyVault/vaults/accessPolicies/write' over scope '.../providers/Microsoft.KeyVault/vaults/<key-vault-name>/accessPolicies/add' or the scope is invalid."
}
```

### ¿Qué pasó internamente?

1. Cuando creas un Azure ML Workspace, Azure despliega automáticamente varios recursos dependientes: **Storage Account**, **Application Insights** y **Key Vault**.
2. El Key Vault se creó correctamente primero dentro del Resource Group `softka-demo`.
3. A continuación, el servicio interno de **Azure Machine Learning** intentó escribir una **Access Policy** en ese Key Vault (`Microsoft.KeyVault/vaults/accessPolicies/write`) para poder leer y administrar secretos.
4. **Azure RBAC bloqueó la operación** con `Unauthorized` porque la identidad interna de Azure ML no tenía permisos de administración sobre ese Key Vault (y/o el Key Vault no estaba configurado con el modelo de permisos esperado).

---

## 3. Cómo lo resolvimos (Paso a paso)

Como el Key Vault ya había quedado creado en el Resource Group, no hizo falta borrar todo; bastó con habilitar el modelo de permisos y otorgar el rol faltante:

1. **Verificar el modelo de permisos del Key Vault**
   - En el portal de Azure, abrir el Resource Group `softka-demo` y entrar al **Key Vault** recién creado.
   - En el menú izquierdo ir a **Access configuration**.
   - Asegurarse de que **Permission model** esté en **Vault access policy** (si estaba en *Azure role-based access control*, cambiarlo a *Vault access policy* y guardar).

2. **Asignar el rol `Key Vault Contributor` a la identidad reportada en el error**
   - Dentro del mismo Key Vault, ir a **Access control (IAM)** → **+ Add** → **Add role assignment**.
   - En **Role**, buscar y seleccionar **Key Vault Contributor**.
   - En **Members** → **+ Select members**, pegar el `object id` (o `client id`) que apareció en el mensaje de error `Unauthorized` y seleccionarlo.
   - Confirmar con **Review + assign**.

3. **Reintentar la creación del Workspace**
   - Esperar aproximadamente **1 minuto** para que se propague la asignación de roles en Azure.
   - Volver a crear el **Azure Machine Learning Workspace** seleccionando el mismo **Key Vault** (y los demás recursos ya creados en `softka-demo`).
   - Ejecutar **Review + create** → **Create**.

> **Nota sobre permisos del usuario:** Para poder asignar roles en **Access control (IAM)** necesitas tener rol **Owner** o **User Access Administrator** en el Resource Group o la suscripción. Si solo tienes **Contributor**, un administrador deberá hacer la asignación por ti o deberás desplegar en un Resource Group donde tengas permisos de propietario.

---

## 4. Por qué era necesario este cambio

### ¿Para qué usa Azure ML el Key Vault?
Azure Machine Learning no guarda contraseñas ni claves en texto plano dentro del workspace. En su lugar, depende de **Azure Key Vault** para almacenar de forma segura:
- Claves de acceso y cadenas de conexión del **Storage Account** y los **Datastores**.
- Credenciales de **Azure Container Registry (ACR)** para imágenes Docker de entrenamiento e inferencia.
- Secretos y llaves SSH/API usados por los clústeres de cómputo y endpoints.

### ¿Por qué hizo falta específicamente `Key Vault Contributor` y `Vault access policy`?
En Azure Key Vault existen dos planos de permisos distintos:

| Plano | Qué controla | Qué necesitaba Azure ML |
| :--- | :--- | :--- |
| **Control Plane (Azure RBAC)** | Administrar el recurso Key Vault (configuración, políticas de acceso). | El rol **Key Vault Contributor**, que incluye la acción `Microsoft.KeyVault/vaults/accessPolicies/write`. |
| **Data Plane (Access Policies)** | Leer, escribir o eliminar secretos, llaves y certificados dentro del Key Vault. | Que el Key Vault acepte **Vault access policies** para que el workspace pueda registrar sus propios permisos sobre los secretos. |

Sin el rol **Key Vault Contributor**, Azure ML no puede ejecutar `accessPolicies/write` durante el aprovisionamiento; y sin esa política registrada, el workspace no podría acceder de forma segura a sus credenciales, por lo que Azure aborta la creación completa del recurso.

---

## 5. Comando útil para diagnosticar errores similares

Si vuelve a ocurrir un `DeploymentFailed` genérico en Azure, puedes obtener el error exacto desde Azure CLI con:

```bash
az deployment operation group list \
  --resource-group softka-demo \
  --name Microsoft.MachineLearningServices \
  --query "[?properties.provisioningState=='Failed'].properties.statusMessage"
```
