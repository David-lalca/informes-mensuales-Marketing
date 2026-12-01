# Guía de configuración

Esta guía te lleva de cero a tu primer informe. Todo es de solo lectura: el programa solo consulta datos y nunca cambia nada en tus cuentas.

Tiempo estimado: 1 a 2 horas, la mayor parte esperando permisos. Haz primero lo que tarda más: el token de desarrollador de Google Ads puede tardar días en aprobarse.

> Regla de oro: los tokens, claves y archivos JSON de credenciales se guardan en tu equipo, fuera del repositorio. Nunca los pegues en chats, correos ni capturas.

**Antes de empezar:** sigue la sección "Instalación" del [README](../README.md) y copia `.env.example` como `.env`. Los pasos de esta guía van rellenando ese archivo.

## 1. Qué necesitas

| Fuente | Qué hace falta |
|---|---|
| Search Console y GA4 | Un proyecto de Google Cloud y una cuenta de servicio |
| Google Ads | Cuenta de administrador (MCC), token de desarrollador y cliente OAuth |
| Meta Ads | Portfolio empresarial, una app de desarrollador y un usuario del sistema |
| Resumen con IA | Una clave de API de Anthropic |

Si no usas una fuente, deja vacío su campo en la ficha del cliente: el informe la omite sin errores.

## 2. Search Console y GA4 (cuenta de servicio)

1. Entra en Google Cloud Console y crea un proyecto (por ejemplo "informes-mensuales").
2. En "APIs y servicios", activa estas dos APIs: **Google Search Console API** y **Google Analytics Data API**.
3. En "IAM y administración", ve a "Cuentas de servicio" y crea una. Puedes llamarla "informes".
4. Dentro de la cuenta, pestaña "Claves", crea una clave de tipo **JSON**. Se descarga un archivo: guárdalo fuera del repositorio y pon su ruta en `.env` como `GOOGLE_SERVICE_ACCOUNT_FILE`.
5. Copia el correo de la cuenta de servicio (termina en `iam.gserviceaccount.com`).
6. **Search Console:** en cada propiedad de tu cliente, "Configuración", "Usuarios y permisos", añade ese correo con permiso **restringido** (solo lectura).
7. **GA4:** en cada propiedad, "Administrar", "Gestión de acceso a la propiedad", añade ese correo con el rol de **Lector**.
8. En la ficha del cliente, apunta:
   - `ga4_property_id`: el identificador de la propiedad de GA4 (solo el número, en "Detalles de la propiedad").
   - `search_console`: la propiedad exactamente como aparece en Search Console, por ejemplo `https://www.example.com/` o `sc-domain:example.com`.

## 3. Google Ads

Necesitas tres cosas: el token de desarrollador, un cliente OAuth y un token de actualización.

1. **Token de desarrollador.** En tu cuenta de administrador (MCC), "Herramientas", "Centro de API". Solicita el acceso; con el nivel básico es suficiente para leer. La aprobación puede tardar unos días. Cuando lo tengas, ponlo en `.env` como `GOOGLE_ADS_DEVELOPER_TOKEN`.
2. **Cliente OAuth.** En el mismo proyecto de Google Cloud, activa la **Google Ads API**. Después, en "APIs y servicios", "Credenciales", crea un ID de cliente OAuth de tipo **Aplicación de escritorio** y pulsa "Descargar JSON". Guarda ese archivo fuera del repositorio y pon su ruta en `.env` como `GOOGLE_OAUTH_CLIENT_FILE`. El programa lee el ID y el secreto desde ese archivo; no los copies sueltos en `.env`.
3. **Token de actualización.** Con `GOOGLE_OAUTH_CLIENT_FILE` y `GOOGLE_ADS_DEVELOPER_TOKEN` ya en `.env`, ejecuta (con el ID de tu MCC):

   ```powershell
   .venv\Scripts\python.exe src\generar_refresh_token.py --mcc 123-456-7890
   ```

   Se abre el navegador: inicia sesión con un usuario que tenga acceso a la cuenta MCC y acepta el permiso. El script guarda en `.env` el token (`GOOGLE_ADS_REFRESH_TOKEN`) sin mostrarlo en pantalla y el ID de la MCC (`GOOGLE_ADS_LOGIN_CUSTOMER_ID`), y al final comprueba el acceso con una consulta de solo lectura. Si tu token de desarrollador aún no está aprobado, añade `--sin-comprobar` para saltarte esa comprobación.

   Google Ads no ofrece un permiso de solo lectura: el que aceptas permite gestionar la cuenta, aunque este programa solo lee. Por eso, usa un usuario con acceso de **solo lectura** en el MCC. Así, aunque alguien robara el token, no podría modificar campañas.

4. En la ficha de cada cliente, apunta su ID de cuenta de Google Ads en `google_ads_customer_id` (con o sin guiones). La cuenta debe estar vinculada a tu MCC.

## 4. Meta Ads (usuario del sistema)

Esta parte es la más larga. La idea: una app de desarrollador y un usuario del sistema con permiso de lectura de anuncios, que genera un token que no caduca.

### 4.1 Tu portfolio empresarial
Necesitas un portfolio en Meta Business Suite (business.facebook.com). Las cuentas publicitarias de tus clientes deben estar en tu portfolio o compartidas contigo como socio. Si el cliente es el propietario, te da acceso desde su portfolio.

### 4.2 Crear la app de desarrollador
1. Entra en developers.facebook.com, "Mis aplicaciones", "Crear aplicación".
2. Nombre de la app (por ejemplo "Informes") y correo de contacto.
3. Caso de uso: **"Crea y administra anuncios con la API de marketing"**.
4. Portfolio empresarial: el tuyo.
5. Pulsa "Crear aplicación". Este paso acepta las condiciones de la plataforma de Meta: léelas antes.

### 4.3 Crear el usuario del sistema
1. En Business Suite, "Configuración", "Usuarios", "Usuarios del sistema", "Añadir".
2. Acepta la política de no discriminación publicitaria que te muestra Meta.
3. Dale un nombre (por ejemplo "Informes") y el rol **Empleado**.

### 4.4 Asignarle la app y las cuentas
1. En "Configuración", "Cuentas", "Aplicaciones", elige tu app, "Asignar personas", marca el usuario del sistema y dale el permiso mínimo ("Probar la aplicación"). Sin este paso, Meta no deja generar el token y muestra "No hay permisos disponibles".
2. En "Cuentas", "Cuentas publicitarias", elige cada cuenta de tus clientes, "Asignar personas", marca el usuario del sistema y activa solo **"Ver rendimiento"**.

### 4.5 Generar el token
1. Selecciona el usuario del sistema y pulsa "Generar identificador".
2. Elige tu app, caducidad **Nunca** y marca solo el permiso **`ads_read`**.
3. Copia el token. Se muestra una sola vez.
4. Guárdalo directamente en `.env` como `META_TOKEN`. No lo pegues en ningún otro sitio.
5. En la ficha de cada cliente, apunta el ID de su cuenta publicitaria en `meta_ads_account_id` (formato `act_` seguido de números; si pones solo los números, el programa añade `act_`).

La versión de la API de Meta se fija con `META_API_VERSION` en `.env` (por defecto `v24.0`).

### 4.6 Comprobar
Genera el informe de un cliente y mira la sección de Meta. Las cifras de inversión, alcance y clics deben coincidir con el Administrador de anuncios. Si difieren un poco, comprueba que comparas el mismo periodo y que el último día no esté aún en curso.

## 5. Clave de Anthropic (resumen con IA)

Crea una clave de API en tu cuenta de Anthropic y guárdala en `.env` como `ANTHROPIC_API_KEY`. El modelo se elige con `CLAUDE_MODELO` (opcional). La clave es opcional: sin ella, el informe se genera sin resumen automático y puedes escribirlo a mano desde el panel.

## 6. Personalizar y probar

1. Revisa que `.env` tenga todo lo que has ido apuntando (puedes compararlo con `.env.example`).
2. Copia `config/marca.ejemplo.json` como `config/marca.json` y personaliza nombre, colores y logo.
3. Crea tu primer cliente desde el panel (`scripts\windows\abrir_panel.bat`) o copiando `clientes/ejemplo.yaml` como `clientes/mi-cliente.yaml`.
4. Genera su informe:

   ```powershell
   .venv\Scripts\python.exe src\main.py --mes anterior --cliente mi-cliente
   ```

   Lo encontrarás en `salida/mi-cliente/AAAA-MM.pdf`.

## 7. Automatizar

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\instalar_tareas.ps1 -ConCopia
```

Se crean la tarea mensual (día 3 a las 9:00) y la copia de seguridad cifrada diaria (13:30). Para la copia, define la carpeta de destino en `.env` como `COPIA_DESTINO` y la contraseña con `scripts\windows\configurar_copia.bat`. Guárdala en un gestor de contraseñas: sin ella no podrás restaurar.

Las tareas se ejecutan con tu sesión de Windows iniciada. Si a esa hora el equipo está apagado, la tarea se lanza en cuanto vuelve a estar disponible, y puede despertarlo de la suspensión. Los registros quedan en `logs/`.

## 8. Problemas frecuentes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Meta: "No hay permisos disponibles" al generar el token | El usuario del sistema no tiene la app asignada | Repite el apartado 4.4, paso 1 |
| Meta: la cuenta no aparece al asignar activos | La cuenta es de otro portfolio y no está compartida contigo | Pide al cliente acceso como socio |
| Search Console o GA4: error de permisos | Falta añadir el correo de la cuenta de servicio | Apartado 2, pasos 6 y 7 |
| Google Ads: "developer token not approved" | El token sigue en revisión | Espera la aprobación del nivel básico |
| Google Ads: "no es de tipo 'Escritorio'" al generar el token | El cliente OAuth se creó con otro tipo | Crea uno de tipo "Aplicación de escritorio" (apartado 3, paso 2) |
| Google Ads: sin datos | La cuenta no está vinculada al MCC | Vincula la cuenta en el MCC |
| Una sección dice "Datos no disponibles" | La fuente falló en esa ejecución | Mira `logs/generacion_mensual.log` (los tokens no aparecen) y repite |
| El informe dice `Sin datos en <mes>` | El cliente no tuvo actividad ese mes | Es correcto; desactiva al cliente si está pausado |
| Cifras de Meta distintas a las del Administrador | Periodo distinto o día aún en curso | Compara el mismo periodo cerrado |

## Variables de `.env`

| Variable | Para qué | Apartado |
|---|---|---|
| `GOOGLE_SERVICE_ACCOUNT_FILE` | Ruta al JSON de la cuenta de servicio | 2 |
| `GOOGLE_OAUTH_CLIENT_FILE` | Ruta al JSON del cliente OAuth de escritorio | 3 |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | Token de desarrollador de Google Ads | 3 |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | ID de la MCC (lo escribe `generar_refresh_token.py --mcc`) | 3 |
| `GOOGLE_ADS_REFRESH_TOKEN` | Token de actualización (lo escribe `generar_refresh_token.py`) | 3 |
| `META_TOKEN` | Token del usuario del sistema de Meta (`ads_read`) | 4 |
| `META_API_VERSION` | Versión de la API de Meta (por defecto `v24.0`) | 4 |
| `ANTHROPIC_API_KEY` | Clave de Anthropic para el resumen (opcional) | 5 |
| `CLAUDE_MODELO` | Modelo de Claude para el resumen (opcional) | 5 |
| `PANEL_PUERTO` | Puerto del panel local (por defecto 5050) | 6 |
| `COPIA_DESTINO` | Carpeta de las copias de seguridad | 7 |
| `COPIA_DIAS` | Días que se conservan las copias (por defecto 30) | 7 |
| `COPIA_SERVICIO` | Nombre de la contraseña en el Administrador de credenciales | 7 |

## Seguridad

- Usa siempre permisos de solo lectura.
- Si un token se filtra, revócalo: en Meta, "Revocar identificadores" en el usuario del sistema; en Google, elimina la clave de la cuenta de servicio o el cliente OAuth.
- No compartas el `.env` ni la carpeta `clientes/`. Están excluidos del repositorio.
