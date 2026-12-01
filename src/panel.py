"""Panel web local para gestionar clientes y generar informes.

Uso:
    python src/panel.py     (o scripts/windows/abrir_panel.bat)

Se abre en http://127.0.0.1:<PANEL_PUERTO> y solo es accesible desde este ordenador.

Seguridad: solo responde a Host 127.0.0.1 o localhost (evita DNS rebinding); toda petición que
cambia algo (POST) debe venir del propio panel según Origin o Referer (evita CSRF); cookie
SameSite=Strict; cabeceras CSP, nosniff y anti-iframe; el logo solo se sirve desde
clientes/logos y aislado.
"""

import logging
import os
import queue
import re
import secrets
import sys
import threading
import webbrowser
from datetime import date, datetime
from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, url_for

import acciones
import clientes
import enlaces
import marca
import resumen
from fuentes.comun import RAIZ, mes_anterior
from informe import CARPETA_SALIDA, MESES, generar
from seguridad import instalar_registro, ocultar

PUERTO = int(os.environ.get("PANEL_PUERTO") or 5050)
CARPETA_PANEL = RAIZ / "panel"
CSS = "panel.css"
PLANTILLA_FICHA = "cliente.html"
PLANTILLA_INICIO = "inicio.html"
MOTIVOS = ["sin datos", "pausado por el cliente", "sin campañas activas", "pendiente de configurar"]

app = Flask(__name__, template_folder=str(CARPETA_PANEL / "plantillas"),
            static_folder=str(CARPETA_PANEL / "estatico"))
app.secret_key = secrets.token_hex(16)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # logos de hasta 5 MB
app.config.update(SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_HTTPONLY=True)

HOSTS_PERMITIDOS = {f"127.0.0.1:{PUERTO}", f"localhost:{PUERTO}"}
ORIGENES_PERMITIDOS = {f"http://{h}" for h in HOSTS_PERMITIDOS}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
       "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

log = logging.getLogger("panel")


# ---------- Seguridad ----------

def _origen_peticion() -> str | None:
    origen = request.headers.get("Origin")
    if origen and origen != "null":
        return origen
    referer = request.headers.get("Referer", "")
    return "/".join(referer.split("/")[:3]) if referer.startswith("http") else None


@app.before_request
def proteger():
    if request.host not in HOSTS_PERMITIDOS:  # DNS rebinding: otra web apuntando su dominio a 127.0.0.1
        log.warning("petición rechazada: Host no permitido")
        abort(400)
    if request.method not in ("GET", "HEAD", "OPTIONS") and _origen_peticion() not in ORIGENES_PERMITIDOS:
        log.warning("petición %s %s rechazada: no viene del panel", request.method, request.path)
        abort(403)


@app.after_request
def cabeceras_seguridad(respuesta):
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    respuesta.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if respuesta.mimetype == "text/html":
        respuesta.headers["Content-Security-Policy"] = CSP
    return respuesta


# ---------- Cola de generación (un informe cada vez, en segundo plano) ----------

tareas: dict[str, dict] = {}
cola: queue.Queue = queue.Queue()


def _trabajador() -> None:
    while True:
        cliente_id, mes, nuevo_resumen = cola.get()
        tareas[cliente_id] = {"estado": "generando", "mes": mes, "mensaje": "Generando informe..."}
        try:
            destino = generar(clientes.cargar_cliente(cliente_id), mes, regenerar_resumen=nuevo_resumen)
            tareas[cliente_id] = {"estado": "ok", "mes": mes, "mensaje": f"Informe listo: {destino.name}"}
        except Exception as error:
            log.exception("Error generando %s %s", cliente_id, mes)
            tareas[cliente_id] = {"estado": "error", "mes": mes, "mensaje": f"Error: {ocultar(error)}"}
        finally:
            cola.task_done()


def encolar(cliente_id: str, mes: str, nuevo_resumen: bool = False) -> None:
    if tareas.get(cliente_id, {}).get("estado") in ("en cola", "generando"):
        return
    tareas[cliente_id] = {"estado": "en cola", "mes": mes, "mensaje": "En cola..."}
    cola.put((cliente_id, mes, nuevo_resumen))


# ---------- Utilidades ----------

def mes_por_defecto() -> str:
    hoy = date.today()
    return mes_anterior(f"{hoy.year}-{hoy.month:02d}")


def mes_valido(valor: str | None) -> str:
    return valor if valor and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", valor) else mes_por_defecto()


def nombre_mes(mes: str) -> str:
    anio, m = mes.split("-")
    return f"{MESES[int(m) - 1].capitalize()} {anio}"


def informes_de(cliente_id: str) -> list[dict]:
    carpeta = CARPETA_SALIDA / cliente_id
    pdfs = sorted(carpeta.glob("*.pdf"), reverse=True) if carpeta.exists() else []
    return [{"mes": p.stem, "nombre": nombre_mes(p.stem),
             "fecha": datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y %H:%M")}
            for p in pdfs if re.fullmatch(r"\d{4}-\d{2}", p.stem)]


def modulos(c: dict) -> list[str]:
    return [etiqueta for campo, etiqueta in (("search_console", "Search Console"), ("ga4_property_id", "GA4"),
                                              ("google_ads_customer_id", "Google Ads"),
                                              ("meta_ads_account_id", "Meta Ads"))
            if str(c.get(campo) or "").strip()]


def cliente_o_404(cliente_id: str) -> dict:
    try:
        return clientes.cargar_cliente(cliente_id)
    except FileNotFoundError:
        abort(404)


@app.template_filter("fecha_es")
def fecha_es(iso) -> str:
    """'2026-12-01' -> '01/12/2026'."""
    texto = str(iso or "")
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto) else ""


@app.context_processor
def globales():
    pendiente = any(t["estado"] in ("en cola", "generando") for t in tareas.values())
    return {"css": CSS, "nombre_mes": nombre_mes, "pendiente": pendiente, "marca": marca.cargar(),
            "css_marca": marca.css_raiz(), "fuentes_url": marca.url_fuentes()}


# ---------- Páginas ----------

@app.get("/")
def inicio():
    mes = mes_valido(request.args.get("mes"))
    orden = "nombre" if request.args.get("orden") == "nombre" else "activos"
    lista = []
    for c in clientes.cargar_clientes():
        informes = informes_de(c["id"])
        lista.append({**c, "modulos": modulos(c), "tarea": tareas.get(c["id"]),
                      "informe_mes": next((i for i in informes if i["mes"] == mes), None),
                      "acciones": acciones.cargar(c["id"], mes)})
    lista.sort(key=lambda c: (orden == "activos" and not c.get("activo"), str(c.get("nombre", "")).lower()))
    return render_template(PLANTILLA_INICIO, clientes=lista, mes=mes, orden=orden, motivos=MOTIVOS,
                           n_activos=sum(1 for c in lista if c.get("activo")))


@app.post("/clientes/<cliente_id>/activo")
def cambiar_activo(cliente_id):
    """Interruptor de la lista: activa o desactiva sin entrar en la ficha."""
    c = cliente_o_404(cliente_id)
    f = request.form
    activo = f.get("activo") == "1"
    c = clientes.cambiar_activo(c["id"], activo, f.get("motivo", ""))
    if activo:
        flash(f"{c['nombre']}: activo. Entra en la generación mensual del día 3.", "ok")
    else:
        motivo = f" ({c['motivo_inactivo']})" if c.get("motivo_inactivo") else ""
        flash(f"{c['nombre']}: inactivo{motivo}. No entra en la generación del día 3.", "ok")
    return redirect(url_for("inicio", mes=mes_valido(f.get("mes")), orden=f.get("orden") or None))


@app.post("/clientes/<cliente_id>/generar-ahora")
def generar_ahora(cliente_id):
    """Genera el informe a mano, también si el cliente está inactivo."""
    c = cliente_o_404(cliente_id)
    f = request.form
    mes = mes_valido(f.get("mes"))
    encolar(c["id"], mes)
    flash(f"Generando el informe de {c['nombre']} ({nombre_mes(mes).lower()}).", "ok")
    return redirect(url_for("inicio", mes=mes, orden=f.get("orden") or None))


@app.post("/generar-todos")
def generar_todos():
    mes = mes_valido(request.form.get("mes"))
    activos = clientes.cargar_clientes(solo_activos=True)
    for c in activos:
        encolar(c["id"], mes)
    flash(f"Generando {len(activos)} informes de {nombre_mes(mes).lower()}.", "ok")
    return redirect(url_for("inicio", mes=mes))


@app.post("/clientes/nuevo")
def nuevo_cliente():
    try:
        cliente_id = clientes.crear(request.form.get("nombre", ""))
    except (FileExistsError, ValueError) as error:
        flash(str(error), "error")
        return redirect(url_for("inicio"))
    flash("Cliente creado. Rellena sus datos y guarda.", "ok")
    return redirect(url_for("ficha", cliente_id=cliente_id))


@app.get("/clientes/<cliente_id>")
def ficha(cliente_id):
    return _render_ficha(cliente_o_404(cliente_id))


def _render_ficha(c: dict, formulario: dict | None = None, errores: list[str] | None = None,
                  estado: int = 200, pestana: str | None = None):
    mes = mes_valido(request.values.get("mes"))
    pestana = pestana or ("enlaces" if request.values.get("pestana") == "enlaces" else "informe")
    try:
        lista_enlaces, error_archivo = enlaces.cargar(c["id"]), None
    except enlaces.ErrorEnlaces as error:  # archivo editado a mano con fallos: se muestran, no se pisa
        lista_enlaces, error_archivo = [], error.errores
    editar = request.values.get("editar", type=int)
    if formulario is None:
        formulario = dict(lista_enlaces[editar]) if editar is not None and 0 <= editar < len(lista_enlaces) else {}
        if formulario:
            formulario["original_dominio"] = formulario["dominio"]
            formulario["original_destino"] = formulario["url_destino"]
    return render_template(
        PLANTILLA_FICHA, c=c, mes=mes, informes=informes_de(c["id"]), tarea=tareas.get(c["id"]),
        acciones=acciones.cargar(c["id"], mes), texto_resumen=resumen.leer(c["id"], mes),
        secciones=clientes.SECCIONES, tiene_logo=bool(str(c.get("logo") or "").strip()),
        pestana=pestana, enlaces=lista_enlaces, error_archivo=error_archivo,
        formulario=formulario, errores=errores or [], editar=editar if formulario else None,
        hoy=date.today().isoformat(),
    ), estado


@app.post("/clientes/<cliente_id>/enlaces")
def guardar_enlace(cliente_id):
    c = cliente_o_404(cliente_id)
    f = request.form
    bruto = {campo: f.get(campo, "") for campo in enlaces.CAMPOS}
    original = (f["original_dominio"], f["original_destino"]) if f.get("original_dominio") else None
    try:
        enlace = enlaces.guardar(c["id"], bruto, str(c.get("web") or ""), original)
    except enlaces.ErrorEnlaces as error:
        # se vuelve a mostrar el formulario con lo escrito y los errores
        return _render_ficha(c, formulario={**bruto, "original_dominio": f.get("original_dominio", ""),
                                            "original_destino": f.get("original_destino", "")},
                             errores=error.errores, estado=400, pestana="enlaces")
    flash(f"Enlace {'actualizado' if original else 'añadido'}: {enlace['dominio']}.", "ok")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=f.get("mes"), pestana="enlaces"))


@app.post("/clientes/<cliente_id>/enlaces/quitar")
def quitar_enlace(cliente_id):
    c = cliente_o_404(cliente_id)
    f = request.form
    try:
        enlaces.quitar(c["id"], f.get("dominio", ""), f.get("url_destino", ""))
        flash(f"Enlace quitado: {f.get('dominio')}.", "ok")
    except enlaces.ErrorEnlaces as error:
        flash(" ".join(error.errores), "error")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=f.get("mes"), pestana="enlaces"))


@app.post("/clientes/<cliente_id>/datos")
def guardar_datos(cliente_id):
    c = cliente_o_404(cliente_id)
    f = request.form
    datos = {
        **c,
        "nombre": f.get("nombre", "").strip() or c["nombre"],
        "activo": f.get("activo") == "on",
        "motivo_inactivo": f.get("motivo_inactivo", "").strip()[:120],
        "web": f.get("web", "").strip(),
        "search_console": f.get("search_console", "").strip(),
        "ga4_property_id": f.get("ga4_property_id", "").strip(),
        "google_ads_customer_id": f.get("google_ads_customer_id", "").strip(),
        "tratamiento": "usted" if f.get("tratamiento") == "usted" else "tu",
        "secciones": [s for s in clientes.SECCIONES if f.get(f"seccion_{s}") == "on"],
    }
    clientes.guardar(c["id"], datos)
    flash("Datos guardados.", "ok")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=f.get("mes")))


@app.post("/clientes/<cliente_id>/logo")
def subir_logo(cliente_id):
    c = cliente_o_404(cliente_id)
    archivo = request.files.get("logo")
    if not archivo or not archivo.filename:
        flash("Elige un archivo de logo.", "error")
    else:
        try:
            clientes.guardar_logo(c["id"], Path(archivo.filename).suffix, archivo.read())
            flash("Logo actualizado.", "ok")
        except ValueError as error:
            flash(str(error), "error")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=request.form.get("mes")))


@app.get("/clientes/<cliente_id>/logo")
def ver_logo(cliente_id):
    c = cliente_o_404(cliente_id)
    logo = str(c.get("logo") or "").strip()
    carpeta = (RAIZ / "clientes" / "logos").resolve()
    ruta = (RAIZ / logo).resolve() if logo else None
    if not ruta or carpeta not in ruta.parents or not ruta.is_file():  # solo logos de clientes/logos
        abort(404)
    respuesta = send_file(ruta)
    respuesta.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    return respuesta


@app.post("/clientes/<cliente_id>/acciones")
def guardar_acciones(cliente_id):
    c = cliente_o_404(cliente_id)
    mes = mes_valido(request.form.get("mes"))
    acciones.guardar(c, mes, request.form.get("realizadas", "").splitlines(),
                     request.form.get("proximos", "").splitlines())
    resumen.guardar(c["id"], mes, request.form.get("resumen", ""))
    if request.form.get("y_generar"):
        encolar(c["id"], mes, nuevo_resumen=request.form.get("y_generar") == "nuevo_resumen")
        flash("Guardado. Generando el informe...", "ok")
    else:
        flash("Acciones y resumen guardados.", "ok")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=mes))


@app.post("/clientes/<cliente_id>/generar")
def generar_cliente(cliente_id):
    c = cliente_o_404(cliente_id)
    mes = mes_valido(request.form.get("mes"))
    encolar(c["id"], mes, nuevo_resumen=request.form.get("nuevo_resumen") == "1")
    return redirect(url_for("ficha", cliente_id=c["id"], mes=mes))


@app.post("/clientes/<cliente_id>/borrar")
def borrar_cliente(cliente_id):
    c = cliente_o_404(cliente_id)
    if request.form.get("confirmacion", "").strip().lower() != c["id"]:
        flash(f"Para borrar, escribe el id del cliente: {c['id']}", "error")
        return redirect(url_for("ficha", cliente_id=c["id"]))
    clientes.borrar(c["id"])
    flash(f"Cliente {c['nombre']} borrado. Sus informes y acciones se conservan.", "ok")
    return redirect(url_for("inicio"))


@app.get("/informes/<cliente_id>/<mes>.pdf")
def ver_pdf(cliente_id, mes):
    if not re.fullmatch(r"[a-z0-9-]+", cliente_id) or not re.fullmatch(r"\d{4}-\d{2}", mes):
        abort(404)
    ruta = CARPETA_SALIDA / cliente_id / f"{mes}.pdf"
    if not ruta.is_file():
        abort(404)
    return send_file(ruta, mimetype="application/pdf",
                     download_name=f"Informe {cliente_id} {mes}.pdf", as_attachment=request.args.get("descargar") == "1")


@app.get("/api/tareas")
def api_tareas():
    return jsonify(tareas)


def main() -> None:
    instalar_registro()
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    threading.Thread(target=_trabajador, daemon=True).start()
    url = f"http://127.0.0.1:{PUERTO}"
    if "--sin-navegador" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"Panel de {marca.cargar()['producto']} en {url}  (cierra esta ventana para apagarlo)")
    app.run(host="127.0.0.1", port=PUERTO, debug=False, threaded=True)


if __name__ == "__main__":
    main()
