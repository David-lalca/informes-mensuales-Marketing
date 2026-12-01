# Informes mensuales

[English](README.en.md) · **Español**

Genera cada mes un informe en PDF por cliente con datos de **Search Console**, **GA4**, **Google Ads**, **Meta Ads** y **enlaces de pago**, más un resumen breve escrito con **Claude**. Incluye un panel web local para gestionar clientes, acciones del mes y enlaces, y una copia de seguridad diaria cifrada.

Pensado para agencias pequeñas: informes visuales, con gráficos y pocos textos, en un lenguaje que el cliente entiende. Todo se ejecuta en tu equipo; no hay servidor ni base de datos.

Mira [`ejemplos/informe_ejemplo.pdf`](ejemplos/informe_ejemplo.pdf): un informe completo con datos **inventados** y la marca neutra por defecto.

## Capturas

Todas con datos inventados y la marca neutra por defecto (se regeneran con `ejemplos/generar_capturas.py`).

| Informe: portada | Informe: resumen del mes |
|---|---|
| ![Portada del informe](docs/capturas/informe_portada.png) | ![Resumen del informe](docs/capturas/informe_resumen.png) |
| **Informe: búsqueda orgánica** | **Informe: Meta Ads** |
| ![Sección de Search Console](docs/capturas/informe_busqueda.png) | ![Sección de Meta Ads](docs/capturas/informe_meta.png) |

| Panel: clientes | Panel: ficha del cliente |
|---|---|
| ![Lista de clientes con interruptor Activo](docs/capturas/panel_clientes.png) | ![Ficha del cliente](docs/capturas/panel_ficha.png) |

![Enlaces de pago en el panel](docs/capturas/panel_enlaces.png)

## Qué incluye el informe

- **Resumen**: la idea principal del mes (texto de Claude, editable) y las cifras clave.
- **Búsqueda orgánica** (Search Console): clics, apariciones, % que hace clic, posición media, evolución diaria, búsquedas y páginas principales.
- **Analítica web** (GA4): personas, visitas, conversiones, canales, dispositivos y páginas más vistas.
- **Google Ads**: inversión, clics, conversiones y coste, por día y por campaña.
- **Meta Ads** (Facebook e Instagram): inversión, alcance, clics en el enlace y resultados por campaña.
- **Enlaces de pago**: visitas que trae cada enlace (GA4, medio referral), coste y coste por visita.
- **Nuestro trabajo**: acciones realizadas y próximos pasos.

Si una fuente falla, el informe se genera igual y esa sección muestra "Datos no disponibles". Si un cliente no tiene datos en el mes, el informe lo indica con `Sin datos en <mes>` (por ejemplo, "Sin datos en noviembre").

## Requisitos

- Windows 10 u 11 (la copia de seguridad, las tareas programadas y el almacén de certificados usan funciones de Windows; el resto es Python estándar).
- Python 3.14.
- Cuentas y accesos (solo lectura):
  - **Google Cloud**: una cuenta de servicio con acceso de lectura a las propiedades de Search Console y GA4 de tus clientes, y un cliente OAuth de escritorio para Google Ads.
  - **Google Ads**: un developer token y una cuenta de administrador (MCC). Recomendado: que el usuario que autoriza tenga acceso de solo lectura.
  - **Meta**: un token de usuario del sistema con el permiso `ads_read`.
  - **Anthropic**: una clave de API para el resumen.

## Instalación

```powershell
git clone <url-del-repositorio> informes-mensuales
cd informes-mensuales
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH="0"; .venv\Scripts\python.exe -m playwright install chromium
```

Chromium se instala dentro de `.venv` para que también lo encuentre la tarea programada.

## Configuración

**Guía paso a paso:** [docs/guia-configuracion.md](docs/guia-configuracion.md) explica cómo obtener cada credencial (Google Cloud, Google Ads, Meta, Anthropic) y qué variable de `.env` rellenar.

1. **Secretos**: copia `.env.example` como `.env` y rellénalo. Guarda los archivos JSON de Google **fuera del repositorio** y pon sus rutas en `.env`.
2. **Token de Google Ads**: `.venv\Scripts\python.exe src\generar_refresh_token.py --mcc 123-456-7890` (abre el navegador; el token se guarda en `.env` sin mostrarse).
3. **Marca**: copia `config/marca.ejemplo.json` como `config/marca.json` y cambia nombre, textos, colores, fuentes y logo (ver abajo).
4. **Clientes**: copia `clientes/ejemplo.yaml` como `clientes/<id>.yaml` (por ejemplo `clientes/tienda-centro.yaml`) o crea el cliente desde el panel. Los campos vacíos omiten esa fuente sin error.

### Marca editable (`config/marca.json`)

| Campo | Para qué |
|---|---|
| `nombre`, `nombre_corto`, `producto` | Nombre de la agencia, sigla de la portada y nombre del panel |
| `descripcion`, `ubicacion` | Se usan en el pie de la portada y en la presentación del resumen |
| `logo` | Ruta a tu logo (png, jpg, svg o webp); si existe sustituye a `nombre_corto` en la portada |
| `pie_portada`, `pie_pagina` | Textos con huecos `{nombre}`, `{descripcion}`, `{ubicacion}`, `{cliente}`, `{mes}` |
| `marca_agua` | Texto en diagonal en todas las páginas (vacío = sin marca de agua) |
| `colores` | `principal`, `acento`, `fondo`, `fondo_suave`, `texto_suave`, `linea` en formato `#RRGGBB` |
| `fuentes` | `titulos`, `texto`, `etiquetas` (nombres de Google Fonts) y `google_fonts` (true o false) |
| `resumen` | `presentacion` y `tono` que recibe Claude para escribir el resumen |

Si `config/marca.json` no existe se usa la marca neutra del ejemplo.

### Clientes (`clientes/<id>.yaml`)

Mira `clientes/ejemplo.yaml`. Campos principales: `nombre`, `activo`, `web`, `search_console`, `ga4_property_id`, `google_ads_customer_id`, `meta_ads_account_id`, `tratamiento` (tu o usted). Los enlaces de pago van en `clientes/<id>-enlaces.json` (ejemplo en `clientes/ejemplo-enlaces.json`) o se gestionan desde el panel.

## Uso

```powershell
# Panel local (http://127.0.0.1:5050)
scripts\windows\abrir_panel.bat

# Informes del mes anterior de todos los clientes activos
.venv\Scripts\python.exe src\main.py --mes anterior

# Un cliente y un mes concretos (aunque esté inactivo)
.venv\Scripts\python.exe src\main.py --mes 2026-10 --cliente tienda-centro

# Gestión de clientes por línea de comandos
.venv\Scripts\python.exe src\clientes.py listar
.venv\Scripts\python.exe src\clientes.py desactivar tienda-centro --motivo "pausado por el cliente"
```

Los informes quedan en `salida/<cliente>/<AAAA-MM>.pdf`. El resumen de Claude se guarda en `acciones/<cliente>/<AAAA-MM>_resumen.txt` y se puede editar desde el panel antes de volver a generar el PDF.

### Tareas programadas

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\instalar_tareas.ps1 -ConCopia
```

Crea la tarea mensual (día 3 a las 9:00) y, con `-ConCopia`, la copia diaria (13:30). Los registros van a `logs/`.

### Copia de seguridad

1. Pon `COPIA_DESTINO` en `.env` (mejor una carpeta sincronizada en la nube).
2. Define la contraseña con `scripts\windows\configurar_copia.bat`. Se guarda en el Administrador de credenciales de Windows; apúntala en un gestor de contraseñas.

Cada copia es un ZIP AES-256 con `salida/`, `clientes/`, `acciones/`, `.env` y las credenciales de Google. Se conservan 30 días (`COPIA_DIAS`). Usa una contraseña larga: el formato ZIP deriva la clave de forma débil.

## Seguridad

- Solo lectura en todas las fuentes: Google Ads con GAQL SearchStream (nunca `mutate`), Meta solo con peticiones GET y permiso `ads_read`, Search Console y GA4 con alcances de solo lectura.
- Los tokens van en cabeceras, nunca en URLs. Los registros y mensajes de error ocultan los valores de `.env` y los patrones de tokens.
- El panel solo escucha en `127.0.0.1`, rechaza otros Host (DNS rebinding) y peticiones POST que no vengan del propio panel (CSRF), y envía cabeceras CSP, nosniff y anti-iframe.
- El PDF se genera con Chromium sin JavaScript y solo puede descargar Google Fonts.
- Nunca subas `.env`, `config/marca.json`, `clientes/`, `salida/`, `acciones/` ni `logs/`: el `.gitignore` ya los excluye.

## Estructura

```
config/            marca.ejemplo.json (marca neutra)
clientes/          ejemplo.yaml y ejemplo-enlaces.json (los reales no se suben)
plantillas/        informe.html e informe.css (PDF)
panel/             plantillas y estáticos del panel
src/               main.py, panel.py, informe.py, resumen.py, clientes.py, enlaces.py, acciones.py,
                   marca.py, seguridad.py, copia_seguridad.py, configurar_copia.py, generar_refresh_token.py
src/fuentes/       search_console.py, ga4.py, ga4_enlaces.py, google_ads.py, meta_api.py, comun.py
scripts/windows/   .bat de uso diario e instalar_tareas.ps1
ejemplos/          informe_ejemplo.pdf y generar_ejemplo.py (datos inventados)
```

Para regenerar el PDF de ejemplo: `.venv\Scripts\python.exe ejemplos\generar_ejemplo.py`.

## Limitaciones

- Textos del informe y del panel en español.
- Probado solo en Windows.
- Meta Ads: los resultados se calculan según el objetivo de optimización de cada campaña (visitas a la página, clics, contactos, interacciones).

## Licencia

[MIT](LICENSE).
