# Monthly Reports

**English** · [Español](README.md)

Generate a monthly PDF report per client with data from Search Console, GA4, Google Ads, Meta Ads and paid links, plus a short summary written with Claude. Includes a local web panel to manage clients, monthly actions and links, and an encrypted daily backup.

Built for small agencies: visual reports, with charts and little text, in language your client understands. Everything runs on your own machine. No server, no database, nothing hosted by anyone else.

See `ejemplos/informe_ejemplo.pdf` for a full sample report with made-up data and the neutral default branding.

> The report, the panel and the generated texts are in Spanish. Contributions to translate them are welcome.

## Screenshots

All with made-up data and the neutral default branding (regenerate them with `ejemplos/generar_capturas.py`).

| Report: cover | Report: monthly summary |
|---|---|
| ![Report cover](docs/capturas/informe_portada.png) | ![Report summary](docs/capturas/informe_resumen.png) |
| **Report: organic search** | **Report: Meta Ads** |
| ![Search Console section](docs/capturas/informe_busqueda.png) | ![Meta Ads section](docs/capturas/informe_meta.png) |

| Panel: clients | Panel: client page |
|---|---|
| ![Client list with the Active switch](docs/capturas/panel_clientes.png) | ![Client page](docs/capturas/panel_ficha.png) |

![Paid links in the panel](docs/capturas/panel_enlaces.png)

## What the report includes

- **Summary:** the main idea of the month (Claude-written text, editable) and the key figures.
- **Organic search (Search Console):** clicks, impressions, CTR, average position, daily trend, top queries and pages.
- **Web analytics (GA4):** users, sessions, conversions, channels, devices and top pages.
- **Google Ads:** spend, clicks, conversions and cost, by day and by campaign.
- **Meta Ads (Facebook and Instagram):** spend, reach, link clicks and results by campaign.
- **Paid links:** visits each link brings (GA4, referral medium), cost and cost per visit.
- **Our work:** actions done and next steps.

If a source fails, the report is still generated and that section shows `Datos no disponibles` (data not available). If a client has no data in a month, the report shows `Sin datos en <mes>` (no data in `<month>`).

## Requirements

- Windows 10 or 11 (backups, scheduled tasks and the credential store use Windows features; the rest is standard Python).
- Python 3.14.
- Read-only access to your sources:
  - **Google Cloud:** a service account with read access to your clients' Search Console and GA4 properties, and a desktop OAuth client for Google Ads.
  - **Google Ads:** a developer token and a manager (MCC) account. Recommended: the authorizing user has read-only access.
  - **Meta:** a system user token with the `ads_read` permission.
  - **Anthropic:** an API key for the summary.

## Install

```powershell
git clone <repository-url> informes-mensuales
cd informes-mensuales
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH="0"; .venv\Scripts\python.exe -m playwright install chromium
```

Chromium is installed inside `.venv` so the scheduled task can find it too.

## Configure

**Step-by-step guide (in Spanish):** [docs/guia-configuracion.md](docs/guia-configuracion.md) explains how to get each credential (Google Cloud, Google Ads, Meta, Anthropic) and which `.env` variable to fill in.

1. **Secrets:** copy `.env.example` to `.env` and fill it in. Keep the Google JSON files outside the repository and put their paths in `.env`.
2. **Google Ads token:** `.venv\Scripts\python.exe src\generar_refresh_token.py --mcc 123-456-7890` (opens the browser; the token is saved to `.env` without being displayed).
3. **Branding:** copy `config/marca.ejemplo.json` to `config/marca.json` and change name, texts, colors, fonts and logo.
4. **Clients:** copy `clientes/ejemplo.yaml` to `clientes/<id>.yaml` or create the client from the panel. Empty fields skip that source without errors.

## Usage

```powershell
# Local panel (http://127.0.0.1:5050)
scripts\windows\abrir_panel.bat

# Reports for the previous month, all active clients
.venv\Scripts\python.exe src\main.py --mes anterior

# One client, one month (even if inactive)
.venv\Scripts\python.exe src\main.py --mes 2026-10 --cliente tienda-centro
```

Reports are saved to `salida/<client>/<YYYY-MM>.pdf`.

## Scheduled tasks

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\instalar_tareas.ps1 -ConCopia
```

Creates the monthly task (day 3 at 9:00) and, with `-ConCopia`, the daily backup (13:30). Logs go to `logs/`.

## Backup

1. Set `COPIA_DESTINO` in `.env` (ideally a cloud-synced folder).
2. Set the password with `scripts\windows\configurar_copia.bat`. It is stored in the Windows Credential Manager; keep a copy in a password manager.

Each backup is an AES-256 ZIP with `salida/`, `clientes/`, `acciones/`, `.env` and the Google credentials, kept for 30 days (`COPIA_DIAS`). Use a long password: the ZIP format derives the key weakly.

## Security

- Read-only on every source: Google Ads via GAQL SearchStream (never mutate), Meta with GET requests and `ads_read` only, Search Console and GA4 with read-only scopes.
- Tokens travel in headers, never in URLs. Logs and error messages hide `.env` values and token patterns.
- The panel only listens on 127.0.0.1, rejects other Host headers (DNS rebinding) and POST requests not coming from the panel itself (CSRF), and sends CSP, nosniff and anti-iframe headers.
- The PDF is generated with Chromium without JavaScript and can only download Google Fonts.
- Never commit `.env`, `config/marca.json`, `clientes/`, `salida/`, `acciones/` or `logs/`. The `.gitignore` already excludes them.

## Limitations

- Report and panel texts are in Spanish.
- Tested on Windows only.
- Meta Ads: results are computed according to each campaign's optimization goal (page views, clicks, contacts, engagement).

## Support

This project is provided as is, with no guaranteed support. Issues and pull requests are welcome, but there is no promise of a reply time. When reporting a problem, include the version and the error message, and never paste tokens or client data.

## License

[MIT](LICENSE).
