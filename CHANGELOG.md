# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen [SemVer](https://semver.org/lang/es/) y se marcan con etiquetas de git (`v1.0.0`).

## [1.0.2] - 2026-12-01

### Añadido
- Guía de configuración paso a paso (`docs/guia-configuracion.md`): Search Console y GA4, Google Ads, Meta Ads, Anthropic, automatización, problemas frecuentes y tabla de variables de `.env`. Enlazada desde `README.md` y `README.en.md`.

## [1.0.1] - 2026-12-01

### Añadido
- README en inglés (`README.en.md`), enlazado con el README en español.
- Capturas del informe y del panel en `docs/capturas/`, con datos inventados, y su generador `ejemplos/generar_capturas.py`.

### Corregido
- README: el texto `Sin datos en <mes>` se veía como "Sin datos en " en GitHub.
- Gráficos: con valores pequeños el eje vertical repetía etiquetas (3, 2, 2, 2...); ahora muestra un decimal cuando hace falta.
- Textos de ejemplo del panel que apuntaban a dominios o nombres reales; ahora usan dominios reservados (`example.com`, `example.org`) y "Tienda Ejemplo".

## [1.0.0] - 2026-12-01

Primera versión pública.

### Añadido
- Informe mensual en PDF por cliente con Search Console, GA4, Google Ads, Meta Ads (Marketing API) y enlaces de pago.
- Resumen breve con Claude, guardado como texto editable.
- Panel web local: clientes con interruptor "Activo" (motivo y fecha), ficha con acciones del mes, resumen y enlaces de pago, y botón "Generar informe ahora".
- Generación mensual de los clientes activos; los inactivos quedan anotados en el registro.
- Marca editable en `config/marca.json`: nombre, textos, colores, fuentes, logo y marca de agua.
- Copia de seguridad diaria cifrada (ZIP AES-256) con contraseña en el Administrador de credenciales de Windows.
- Instalador de tareas programadas de Windows.
- Informe de ejemplo con datos inventados y su generador.

### Seguridad
- Solo lectura en todas las fuentes de datos.
- Registros y errores sin secretos.
- Panel protegido frente a CSRF y DNS rebinding, con cabeceras CSP, nosniff y anti-iframe.
- PDF generado sin JavaScript y con acceso de red limitado a Google Fonts.
