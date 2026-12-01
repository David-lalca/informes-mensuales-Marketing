"""Genera las capturas de docs/capturas/ con datos TOTALMENTE INVENTADOS (no llama a ninguna API).

Copia el repositorio a una carpeta temporal, crea allí tres clientes de ejemplo (uno inactivo),
sus acciones y el informe de ejemplo, arranca el panel en esa copia y hace las capturas del
informe y del panel. El repositorio no se modifica salvo docs/capturas/.

Uso:
    .venv/Scripts/python.exe ejemplos/generar_capturas.py
"""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "docs" / "capturas"
MES = "2026-10"
PUERTO = 5077

CLIENTES = {
    "cliente-demo": """nombre: "Cliente Demo"
activo: true
web: "https://www.example.com/"
search_console: "sc-domain:example.com"
ga4_property_id: "123456789"
google_ads_customer_id: "123-456-7890"
meta_ads_account_id: "act_1234567890"
tratamiento: "tu"
""",
    "tienda-ejemplo": """nombre: "Tienda Ejemplo"
activo: true
web: "https://tienda.example.net/"
meta_ads_account_id: "act_9876543210"
tratamiento: "usted"
""",
    "restaurante-ejemplo": """nombre: "Restaurante Ejemplo"
activo: false
motivo_inactivo: "pausado por el cliente"
fecha_estado: "2026-09-15"
web: "https://restaurante.example.org/"
search_console: "sc-domain:restaurante.example.org"
tratamiento: "usted"
""",
}
ACCIONES = """# Acciones para Cliente Demo · Octubre 2026

## Realizadas
- Revisión de los títulos de las páginas de productos
- Nueva campaña de otoño en Facebook e Instagram
- Artículo en el blog: guía de regalos

## Próximos pasos
- Preparar la campaña de Navidad
- Mejorar la velocidad de la página de inicio
"""
RESUMEN = ("Octubre ha sido un buen mes para Cliente Demo: más visitas desde Google y más personas en la web "
           "que en septiembre. Los anuncios de otoño han traído tráfico a buen precio. (Datos de ejemplo.)")


def preparar_copia(base: Path) -> Path:
    copia = base / "repo"
    shutil.copytree(RAIZ, copia, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "docs", "salida",
                                                               "acciones", "logs", ".env"))
    for cid, texto in CLIENTES.items():
        (copia / "clientes" / f"{cid}.yaml").write_text(texto, encoding="utf-8")
    shutil.copy(RAIZ / "clientes" / "ejemplo-enlaces.json", copia / "clientes" / "cliente-demo-enlaces.json")
    carpeta = copia / "acciones" / "cliente-demo"
    carpeta.mkdir(parents=True)
    (carpeta / f"{MES}.txt").write_text(ACCIONES, encoding="utf-8")
    (carpeta / f"{MES}_resumen.txt").write_text(RESUMEN + "\n", encoding="utf-8")
    return copia


def html_del_informe(copia: Path) -> str:
    """Genera el PDF de ejemplo en la copia (para que el panel lo muestre) y devuelve su HTML."""
    g = runpy.run_path(str(copia / "ejemplos" / "generar_ejemplo.py"), run_name="capturas")
    informe = g["informe"]
    cliente = {"id": "cliente-demo", "nombre": "Cliente Demo", "web": "https://www.example.com/", "idioma": "es",
               "secciones": ["resumen", "search_console", "ga4", "google_ads"]}
    datos = {"search_console": g["search_console"](), "ga4": g["ga4"](), "google_ads": g["google_ads"](),
             "meta_ads": g["meta_ads"](), "enlaces": g["enlaces"]()}
    acciones = {"realizadas": ["Revisión de los títulos de las páginas de productos",
                               "Nueva campaña de otoño en Facebook e Instagram"],
                "proximos": ["Preparar la campaña de Navidad"]}
    html = informe.render_html(cliente, MES, datos, {"resumen": RESUMEN}, acciones)
    destino = copia / "salida" / "cliente-demo" / f"{MES}.pdf"
    destino.parent.mkdir(parents=True)
    informe.html_a_pdf(html, destino)
    return html


def esperar_panel(url: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("el panel no arranca")


def main() -> None:
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")
    from playwright.sync_api import sync_playwright

    DESTINO.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        copia = preparar_copia(Path(tmp))
        sys.path.insert(0, str(copia / "src"))
        html = html_del_informe(copia)

        entorno = {**os.environ, "PANEL_PUERTO": str(PUERTO), "PYTHONIOENCODING": "utf-8"}
        panel = subprocess.Popen([sys.executable, str(copia / "src" / "panel.py"), "--sin-navegador"],
                                 cwd=copia, env=entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        url = f"http://127.0.0.1:{PUERTO}"
        try:
            esperar_panel(url)
            with sync_playwright() as p:
                navegador = p.chromium.launch()

                # Informe: portada y secciones, a tamaño A4 en pantalla
                pagina = navegador.new_page(viewport={"width": 794, "height": 1123}, device_scale_factor=1.5,
                                            java_script_enabled=False)
                pagina.emulate_media(media="print")
                pagina.set_content(html, wait_until="networkidle")
                pagina.screenshot(path=DESTINO / "informe_portada.png")
                secciones = pagina.locator("section.seccion")
                for indice, nombre in ((0, "informe_resumen"), (1, "informe_busqueda"), (4, "informe_meta")):
                    secciones.nth(indice).screenshot(path=DESTINO / f"{nombre}.png")

                # Panel: lista de clientes y ficha
                pagina = navegador.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=1.25)
                pagina.goto(f"{url}/?mes={MES}", wait_until="networkidle")
                pagina.screenshot(path=DESTINO / "panel_clientes.png", full_page=True)
                pagina.goto(f"{url}/clientes/cliente-demo?mes={MES}", wait_until="networkidle")
                pagina.screenshot(path=DESTINO / "panel_ficha.png")
                pagina.goto(f"{url}/clientes/cliente-demo?mes={MES}&pestana=enlaces", wait_until="networkidle")
                pagina.screenshot(path=DESTINO / "panel_enlaces.png")
                navegador.close()
        finally:
            panel.terminate()
            panel.wait(timeout=10)
    for f in sorted(DESTINO.glob("*.png")):
        print(f"Generado: {f.relative_to(RAIZ)} ({f.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
