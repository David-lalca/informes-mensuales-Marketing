"""Une los datos de las fuentes, calcula los indicadores, dibuja los gráficos y genera el PDF.

- Fuentes: Search Console, GA4, Google Ads, Meta Ads (Marketing API) y enlaces de pago (GA4).
- Si una fuente, el resumen o la preparación de una sección fallan, el informe sale igual y esa
  sección muestra "Datos no disponibles"; el error solo va al log, sin secretos.
- Si el cliente no tiene datos ese mes, el resumen y las secciones sin actividad dicen
  "Sin datos en <mes>".
- La marca (nombre, colores, fuentes, textos) sale de config/marca.json (ver src/marca.py).
- Chromium genera el PDF sin JavaScript y solo puede descargar Google Fonts.
"""

import base64
import calendar
import io
import json
import logging
import mimetypes
import re
from pathlib import Path
from urllib.parse import urlparse

import os

# Chromium instalado dentro de .venv (no en AppData), para que funcione igual desde
# la tarea programada de Windows. Se instala con: PLAYWRIGHT_BROWSERS_PATH=0 playwright install chromium
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright

import acciones
import enlaces
import marca
import resumen
from fuentes import ga4, ga4_enlaces, google_ads, meta_api, search_console
from seguridad import ocultar
from fuentes.comun import RAIZ, mes_anterior

PLANTILLA_HTML = "informe.html"  # resumen con Meta, "Sin datos" y "Datos no disponibles"
PLANTILLA_CSS = "informe.css"
CARPETA_SALIDA = RAIZ / "salida"

FUENTES = {"search_console": search_console, "ga4": ga4, "google_ads": google_ads}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

_COLORES = marca.cargar()["colores"]
PRINCIPAL, ACENTO, TEXTO_SUAVE, LINEA = (_COLORES[k] for k in ("principal", "acento", "texto_suave", "linea"))

log = logging.getLogger("informe")
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)


# ---------- Formato español ----------

def numero(v, decimales: int = 0) -> str:
    texto = f"{float(v or 0):,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def decimal(v) -> str:
    return numero(v, 1)


def porcentaje(v) -> str:
    return f"{numero(v, 1)} %"


def euros(v) -> str:
    return f"{numero(v, 2)} €"


FORMATOS = {"n": numero, "d": decimal, "p": porcentaje, "e": euros}


# ---------- Recogida de datos ----------

def recopilar(cliente: dict, mes: str) -> dict:
    """Llama a cada fuente configurada. Un fallo no detiene el resto: queda como {'error': ...}."""
    secciones = cliente.get("secciones") or list(FUENTES)
    datos = {}
    for nombre, modulo in FUENTES.items():
        if nombre not in secciones:
            continue
        try:
            resultado = modulo.obtener(cliente, mes)
        except Exception as error:
            resultado = _fallo(cliente, nombre, error)
        if resultado is not None:
            datos[nombre] = resultado
    try:
        resultado = ga4_enlaces.obtener(cliente, mes, enlaces.cargar(cliente["id"]))
    except Exception as error:
        resultado = _fallo(cliente, "enlaces de pago", error)
    if resultado is not None:  # sin enlaces (o todos dados de alta después del mes): sin sección
        datos["enlaces"] = resultado
    meta = _meta(cliente, mes)
    if meta is not None:
        datos["meta_ads"] = meta
    return datos


def _fallo(cliente: dict, fuente: str, error: Exception) -> dict:
    """Registra el fallo (sin secretos) y devuelve el marcador de sección no disponible."""
    texto = ocultar(f"{type(error).__name__}: {error}")
    log.warning("%s: fallo en %s: %s", cliente.get("id"), fuente, texto)
    return {"error": texto}


def _meta(cliente: dict, mes: str) -> dict | None:
    """con meta_ads_account_id se extrae de la Marketing API; si falla, sección no disponible
    (no se usa un JSON anterior, que podría estar incompleto). Sin cuenta: JSON manual si existe."""
    if str(cliente.get("meta_ads_account_id") or "").strip():
        try:
            meta_api.extraer(cliente, mes)
        except Exception as error:
            return _fallo(cliente, "meta_ads", error)
    return cargar_meta(cliente["id"], mes)


def cargar_meta(cliente_id: str, mes: str) -> dict | None:
    """Lee salida/<cliente>/<mes>-meta.json si existe. Sin archivo: None (sección omitida)."""
    archivo = CARPETA_SALIDA / cliente_id / f"{mes}-meta.json"
    if not archivo.is_file():
        return None
    try:
        return json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        log.warning("%s: no puedo leer %s: %s", cliente_id, archivo.name, error)
        return {"error": ocultar(f"{type(error).__name__}: {error}")}


# ---------- Indicadores ----------

def kpi(etiqueta: str, totales: dict, clave: str, formato: str = "n",
        inverso: bool = False, neutro: bool = False) -> dict:
    """inverso: bajar es bueno (posición, CPC). neutro: no se valora (inversión)."""
    var = totales["variacion"].get(clave)
    if var is None:
        texto, sentido = "nuevo", "neutra"
    else:
        flecha = "▲" if var > 0 else "▼" if var < 0 else "="
        texto = f"{flecha} {numero(abs(var), 1)} %"
        if neutro or var == 0:
            sentido = "neutra"
        else:
            sentido = "buena" if (var > 0) != inverso else "mala"
    fmt = FORMATOS[formato]
    return {
        "etiqueta": etiqueta,
        "valor": fmt(totales["actual"][clave]),
        "anterior": fmt(totales["anterior"][clave]),
        "actual_num": totales["actual"][clave],
        "anterior_num": totales["anterior"][clave],
        "variacion": texto,
        "sentido": sentido,
    }


def comparativa(kpis: list[dict]) -> list[dict]:
    """Barras mes actual frente a anterior, escaladas por indicador."""
    filas = []
    for k in kpis:
        maximo = max(k["actual_num"], k["anterior_num"]) or 1
        filas.append({**k, "ancho_actual": k["actual_num"] / maximo * 100,
                      "ancho_anterior": k["anterior_num"] / maximo * 100})
    return filas


def ranking(items: list[dict], etiqueta: str, valor: str, formato=numero, limite: int = 5,
            texto_valor=None) -> list[dict]:
    """Top N con ancho de barra relativo al primero."""
    items = items[:limite]
    maximo = max((i[valor] for i in items), default=0) or 1
    return [{"etiqueta": i[etiqueta], "valor": texto_valor(i) if texto_valor else formato(i[valor]),
             "ancho": i[valor] / maximo * 100} for i in items]


# ---------- Gráficos (SVG con la paleta de marca) ----------

def _estilo_ejes(ax) -> None:
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(LINEA)
    ax.tick_params(colors=TEXTO_SUAVE, labelsize=8, length=0)
    ax.grid(axis="y", color=LINEA, linewidth=0.6)
    ax.set_axisbelow(True)
    # con valores pequeños las marcas caen en medios (0,5; 1,5): un decimal solo cuando hace falta
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: numero(v, 0 if float(v).is_integer() else 1)))


def _a_svg(fig) -> str:
    buffer = io.StringIO()
    fig.savefig(buffer, format="svg", transparent=True, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    svg = buffer.getvalue()
    svg = svg[svg.index("<svg"):]
    return re.sub(r'<svg([^>]*?) width="[^"]+" height="[^"]+"', r"<svg\1", svg, count=1)


def grafico_diario(evolucion: list[dict], clave: str, anterior: list[dict] | None = None,
                   formato=numero, hasta: int | None = None) -> str:
    """Área lima con el mes actual y línea gris discontinua con el mes anterior, por día del mes.

    formato del valor del pico (p. ej. euros) y 'hasta': último día con datos; los
    días posteriores quedan en blanco en vez de en cero (mes en curso).
    """
    if not evolucion:
        return ""
    dias, valores = _mes_completo(evolucion, clave)
    ultimo = dias[-1]
    if hasta:
        dias, valores = dias[:hasta], valores[:hasta]
    fig, ax = plt.subplots(figsize=(7.4, 2.1))
    ax.fill_between(dias, valores, color=ACENTO, alpha=0.85, linewidth=0)
    tope = max(valores)
    if anterior:
        dias_ant, valores_ant = _mes_completo(anterior, clave)
        ax.plot(dias_ant, valores_ant, color=TEXTO_SUAVE, linewidth=1.2, linestyle=(0, (4, 3)))
        tope = max(tope, max(valores_ant))
        ultimo = max(ultimo, dias_ant[-1])
    ax.plot(dias, valores, color=PRINCIPAL, linewidth=1.6)
    if max(valores) > 0:
        pico = valores.index(max(valores))
        ax.scatter([dias[pico]], [valores[pico]], color=PRINCIPAL, s=14, zorder=3)
        ax.annotate(formato(valores[pico]), (dias[pico], valores[pico]), textcoords="offset points",
                    xytext=(0, 6), ha="center", fontsize=8, color=PRINCIPAL, fontweight="bold")
    ax.set_xlim(1, ultimo)
    ax.set_ylim(0, tope * 1.2 or 1)
    ax.set_xticks(_marcas_dias(ultimo))
    _estilo_ejes(ax)
    return _a_svg(fig)


def _mes_completo(evolucion: list[dict], clave: str) -> tuple[list[int], list[float]]:
    """Serie del día 1 al último del mes, con 0 en los días que la fuente no devuelve."""
    anio, mes = map(int, evolucion[0]["fecha"][:7].split("-"))
    total_dias = calendar.monthrange(anio, mes)[1]
    por_dia = {int(e["fecha"][-2:]): e[clave] or 0 for e in evolucion}
    dias = list(range(1, total_dias + 1))
    return dias, [por_dia.get(d, 0) for d in dias]


def _marcas_dias(ultimo: int) -> list[int]:
    """1, 5, 10, 15, 20, 25 y el último día (si no queda pegado al 25)."""
    marcas = [1, 5, 10, 15, 20, 25]
    return marcas + [ultimo] if ultimo - 25 >= 3 else marcas


plt.rcParams.update({
    "svg.fonttype": "none",  # el texto queda como texto y usa las fuentes del informe
    "font.family": "sans-serif",
    "font.sans-serif": ["Inter", "Calibri", "Arial", "DejaVu Sans"],
})


# ---------- Secciones ----------

def _ruta(url: str) -> str:
    """URL completa o ruta -> ruta legible. La raíz se muestra como 'Portada'."""
    ruta = urlparse(url).path or "/"
    return "Portada" if ruta == "/" else ruta


def _destacados(datos: dict) -> list[dict]:
    lista = []
    sc = datos.get("search_console", {})
    if sc.get("top_consultas"):
        q = sc["top_consultas"][0]
        lista.append({"etiqueta": "Búsqueda estrella", "valor": q["consulta"],
                      "detalle": f"{numero(q['clics'])} clics desde Google"})
    ga = datos.get("ga4", {})
    if ga.get("canales"):
        total = sum(c["sesiones"] for c in ga["canales"]) or 1
        c = ga["canales"][0]
        lista.append({"etiqueta": "Por dónde llegan más", "valor": CANALES.get(c["canal"], c["canal"]),
                      "detalle": f"{numero(c['sesiones'] / total * 100)} % de las visitas"})
    if ga.get("dispositivos"):
        total = sum(d["sesiones"] for d in ga["dispositivos"]) or 1
        d = ga["dispositivos"][0]
        lista.append({"etiqueta": "Dispositivo más usado",
                      "valor": DISPOSITIVOS.get(d["dispositivo"], d["dispositivo"].capitalize()),
                      "detalle": f"{numero(d['sesiones'] / total * 100)} % de las visitas"})
    if ga.get("top_paginas"):
        p = ga["top_paginas"][0]
        lista.append({"etiqueta": "Página más vista", "valor": _ruta(p["pagina"]),
                      "detalle": f"{numero(p['vistas'])} vistas"})
    return lista


# Nombres de GA4 traducidos a algo que el cliente entienda
CANALES = {
    "Organic Search": "Búsqueda en Google",
    "Direct": "Acceso directo",
    "Paid Search": "Anuncios en buscadores",
    "Paid Social": "Anuncios en redes",
    "Organic Social": "Redes sociales",
    "Referral": "Enlaces de otras webs",
    "Email": "Email",
    "AI Assistant": "Asistentes de IA",
    "Paid Other": "Otra publicidad",
    "Display": "Anuncios display",
    "Paid Video": "Anuncios en vídeo",
    "Organic Video": "Vídeo",
    "Cross-network": "Campañas multicanal",
    "Organic Shopping": "Shopping",
    "Paid Shopping": "Anuncios de Shopping",
    "SMS": "SMS",
    "Unassigned": "Sin identificar",
}

DISPOSITIVOS = {"mobile": "Móvil", "desktop": "Ordenador", "tablet": "Tablet", "smart tv": "Televisión"}
COLORES_ROSCO = [PRINCIPAL, ACENTO, "#BDBDBD", "#E8E8E8"]


def _seccion_sc(d: dict) -> dict:
    t = d["totales"]
    return {
        "kpis": [
            kpi("Clics desde Google", t, "clics"),
            kpi("Veces que apareces", t, "impresiones"),
            kpi("% que hace clic", t, "ctr", "p"),
            kpi("Posición media", t, "posicion", "d", inverso=True),
        ],
        "grafico": grafico_diario(d["evolucion"], "clics", d.get("evolucion_anterior")),
        "consultas": ranking(d["top_consultas"], "consulta", "clics",
                             texto_valor=lambda i: f"{numero(i['clics'])} clics"),
        "paginas": ranking([{**p, "pagina": _ruta(p["pagina"])} for p in d["top_paginas"]], "pagina", "clics",
                           texto_valor=lambda i: f"{numero(i['clics'])} clics"),
    }


def _rosco(dispositivos: list[dict]) -> tuple[list[dict], str]:
    total = sum(x["sesiones"] for x in dispositivos) or 1
    filas, tramos, acumulado = [], [], 0.0
    for i, x in enumerate(dispositivos[:4]):
        cuota = x["sesiones"] / total * 100
        color = COLORES_ROSCO[i]
        tramos.append(f"{color} {acumulado:.2f}% {acumulado + cuota:.2f}%")
        acumulado += cuota
        filas.append({"etiqueta": DISPOSITIVOS.get(x["dispositivo"], x["dispositivo"].capitalize()),
                      "cuota": cuota, "color": color})
    if acumulado < 100:
        tramos.append(f"{COLORES_ROSCO[-1]} {acumulado:.2f}% 100%")
    return filas, f"conic-gradient({', '.join(tramos)})"


def _seccion_ga4(d: dict) -> dict:
    t = d["totales"]
    total = sum(c["sesiones"] for c in d["canales"]) or 1
    canales = [{**c, "canal": CANALES.get(c["canal"], c["canal"])} for c in d["canales"]]
    dispositivos, fondo = _rosco(d.get("dispositivos", []))
    return {
        "kpis": [
            kpi("Personas", t, "usuarios"),
            kpi("Visitas", t, "sesiones"),
            kpi("Conversiones", t, "conversiones"),
            kpi("Visitas con interés", t, "tasa_interaccion", "p"),
        ],
        "grafico": grafico_diario(d["evolucion"], "sesiones", d.get("evolucion_anterior")),
        "canales": ranking(canales, "canal", "sesiones", limite=6,
                           texto_valor=lambda c: f"{numero(c['sesiones'] / total * 100)} %"),
        "dispositivos": dispositivos,
        "rosco_fondo": fondo,
        "paginas": ranking([{**p, "pagina": _ruta(p["pagina"])} for p in d["top_paginas"]], "pagina", "vistas",
                           texto_valor=lambda p: f"{numero(p['vistas'])} vistas"),
    }


def _seccion_ads(d: dict) -> dict:
    t = d["totales"]
    return {
        "kpis": [
            kpi("Inversión", t, "gasto", "e", neutro=True),
            kpi("Clics", t, "clics"),
            kpi("Conversiones", t, "conversiones", "d"),
            kpi("Coste por conversión", t, "coste_conversion", "e", inverso=True),
        ],
        "secundarios": [
            kpi("Veces que se vio el anuncio", t, "impresiones"),
            kpi("% que hace clic", t, "ctr", "p"),
            kpi("Coste medio por clic", t, "cpc", "e", inverso=True),
        ],
        "grafico": grafico_diario(d["evolucion"], "gasto", d.get("evolucion_anterior")),
        "campanas": ranking(d["campanas"], "campana", "gasto", limite=8,
                            texto_valor=lambda c: f"{euros(c['gasto'])} · {decimal(c['conversiones'])} conv."),
    }


TIPOS_RESULTADO = {
    "Omni landing page view": "Visitas a la página",
    "Landing page view": "Visitas a la página",
    "Link click": "Clics en el enlace",
    "Lead": "Contactos",
    "Reach": "Personas alcanzadas",
    "Post engagement": "Interacciones",
}
COSTE_POR = {
    "Visitas a la página": "Coste por visita",
    "Clics en el enlace": "Coste por clic",
    "Contactos": "Coste por contacto",
    "Personas alcanzadas": "Coste por persona",
    "Interacciones": "Coste por interacción",
}


def _nombre_campana(nombre: str) -> str:
    """'[10/11/26] Cliente Demo | Campaña de otoño' -> 'Campaña de otoño'."""
    limpio = re.sub(r"^\[[^\]]*\]\s*", "", nombre or "")
    return limpio.rsplit(" | ", 1)[-1].strip() or nombre


def _dato(etiqueta: str, valor: str, pie: str = "") -> dict:
    """Cifra sin comparación con el mes anterior (Meta Ads solo trae el mes actual)."""
    return {"etiqueta": etiqueta, "valor": valor, "variacion": None, "pie": pie}


def _fecha_corta(iso: str) -> str:
    anio, m, d = iso[:10].split("-")
    return f"{int(d)} {MESES[int(m) - 1][:3]}."


def _seccion_meta(d: dict) -> dict:
    t = d["totales"]
    tipos = {c.get("tipo_resultado") for c in d.get("campanas", []) if c.get("tipo_resultado")}
    tipo = TIPOS_RESULTADO.get(tipos.pop(), "Resultados") if len(tipos) == 1 else "Resultados"
    periodo = d.get("periodo", {})
    pie = f"Del {_fecha_corta(periodo['desde'])} al {_fecha_corta(periodo['hasta'])}" if periodo else ""
    campanas = sorted(d.get("campanas", []), key=lambda c: c["gasto"], reverse=True)
    return {
        "kpis": [
            _dato("Inversión", euros(t["gasto"]), pie),
            _dato("Personas alcanzadas", numero(t["alcance"]), pie),
            _dato("Clics en el enlace", numero(t["clics_enlace"]), pie),
            _dato(tipo, numero(t["resultados"]), pie),
        ],
        "secundarios": [
            _dato("Veces que se vio el anuncio", numero(t["impresiones"])),
            _dato("Coste por clic en el enlace",
                  euros(t["gasto"] / t["clics_enlace"]) if t["clics_enlace"] else "-"),
            _dato(COSTE_POR.get(tipo, "Coste por resultado"),
                  euros(t["gasto"] / t["resultados"]) if t["resultados"] else "-"),
        ],
        "grafico": grafico_diario(d.get("dias", []), "gasto", formato=euros,
                                  hasta=int(periodo["hasta"][8:10]) if periodo else None),
        "campanas": [
            {"nombre": _nombre_campana(c["nombre"]), "gasto": euros(c["gasto"]),
             "alcance": numero(c["alcance"]), "clics": numero(c["clics_enlace"]),
             "resultados": numero(c["resultados"]),
             "coste_resultado": euros(c["gasto"] / c["resultados"]) if c["resultados"] else "-"}
            for c in campanas
        ],
        "tipo_resultado": tipo,
        "extraccion": _fecha_corta(d["fecha_extraccion"]) if d.get("fecha_extraccion") else "",
        "parcial": bool(periodo) and _periodo_parcial(periodo),
        "hasta": _fecha_corta(periodo["hasta"]) if periodo else "",
    }


def _periodo_parcial(periodo: dict) -> bool:
    """True si los datos no llegan al último día del mes."""
    anio, m, dia = map(int, periodo["hasta"][:10].split("-"))
    return dia < calendar.monthrange(anio, m)[1]


def duracion(segundos) -> str:
    """75 -> '1 min 15 s'; 0 -> '0 s'."""
    s = int(round(float(segundos or 0)))
    if s < 60:
        return f"{s} s"
    m, s = divmod(s, 60)
    return f"{m} min {s:02d} s" if s else f"{m} min"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{numero(n)} {singular if n == 1 else plural}"


def _lectura_enlaces(filas: list[dict], total: dict, mes_nombre: str) -> str:
    """Una frase sencilla para el cliente."""
    n = len(filas)
    sujeto = "el enlace" if n == 1 else f"los {n} enlaces"
    verbo = "trajo" if n == 1 else "trajeron"
    if total["mes"]["sesiones"]:
        frase = f"En {mes_nombre}, {sujeto} {verbo} {_plural(total['mes']['sesiones'], 'visita', 'visitas')} a la web"
        if n > 1:
            mejor = max(filas, key=lambda f: f["mes"]["sesiones"])
            frase += f"; el que más, {mejor['dominio']} ({numero(mejor['mes']['sesiones'])})"
        frase += "."
    else:
        frase = f"En {mes_nombre}, {sujeto} no {verbo} visitas."
    acumuladas = total["acumulado"]["sesiones"]
    if acumuladas:
        frase += f" Desde su alta suman {_plural(acumuladas, 'visita', 'visitas')}"
        frase += f", a {euros(total['coste'] / acumuladas)} por visita." if total["coste"] else ", sin coste."
    else:
        frase += " Desde su alta todavía no han traído ninguna visita."
    return frase


def _seccion_enlaces(d: dict) -> dict:
    filas = d["enlaces"]
    total = {}
    for p in ("mes", "acumulado"):
        total[p] = {k: sum(f[p][k] for f in filas)
                    for k in ("sesiones", "usuarios", "sesiones_interaccion", "eventos_clave")}
        # duración media del total: ponderada por sesiones
        total[p]["duracion_media"] = (sum(f[p]["duracion_media"] * f[p]["sesiones"] for f in filas)
                                      / total[p]["sesiones"]) if total[p]["sesiones"] else 0
    total["coste"] = sum(f["coste"] for f in filas)

    def fila(nombre: str, detalle: str, alta: str, coste: float, m: dict, a: dict) -> dict:
        if not coste:
            coste_visita = "-"
        elif a["sesiones"]:
            coste_visita = euros(coste / a["sesiones"])
        else:
            coste_visita = "sin visitas"
        return {"nombre": nombre, "detalle": detalle, "alta": alta,
                "sesiones": numero(m["sesiones"]), "usuarios": numero(m["usuarios"]),
                "interaccion": numero(m["sesiones_interaccion"]), "duracion": duracion(m["duracion_media"]),
                "eventos": numero(m["eventos_clave"]), "acumuladas": numero(a["sesiones"]),
                "coste": euros(coste) if coste else "Gratis", "coste_visita": coste_visita,
                "cero": m["sesiones"] == 0}

    orden = sorted(filas, key=lambda f: (-f["mes"]["sesiones"], -f["acumulado"]["sesiones"], f["dominio"]))
    return {
        "filas": [fila(f["dominio"], _ruta(f["url_destino"]), _fecha_alta(f["fecha_alta"]), f["coste"],
                       f["mes"], f["acumulado"]) for f in orden],
        "total": fila("Total", "", "", total["coste"], total["mes"], total["acumulado"]),
        "con_eventos": any(f[p]["eventos_clave"] for f in filas for p in ("mes", "acumulado")),
        "lectura": _lectura_enlaces(filas, total, MESES[int(d["mes"][5:]) - 1]),
        "hasta": _fecha_corta(d["hasta"]),
    }


def _fecha_alta(iso: str) -> str:
    anio, m, d = iso.split("-")
    return f"{int(d)}/{int(m)}/{anio[2:]}"


def _kpis_resumen(datos: dict) -> list[dict]:
    lista = []
    if "totales" in datos.get("search_console", {}):
        lista.append(kpi("Clics desde Google", datos["search_console"]["totales"], "clics"))
    if "totales" in datos.get("ga4", {}):
        t = datos["ga4"]["totales"]
        lista += [kpi("Usuarios web", t, "usuarios"), kpi("Conversiones web", t, "conversiones")]
    ads = datos.get("google_ads", {})
    if ads.get("campanas"):
        lista.append(kpi("Inversión Google Ads", ads["totales"], "gasto", "e", neutro=True))
    t = _meta_activa(datos)
    if t:  # Meta no tiene mes anterior, sus cifras van sin comparación
        lista += [_dato("Inversión Meta Ads", euros(t["gasto"]), "Facebook e Instagram"),
                  _dato("Personas alcanzadas", numero(t["alcance"]), "Meta Ads"),
                  _dato("Clics en el enlace", numero(t["clics_enlace"]), "Meta Ads")]
    return lista[:4]


def _meta_activa(datos: dict) -> dict | None:
    meta = datos.get("meta_ads") or {}
    t = meta.get("totales") or {}
    return t if "error" not in meta and (t.get("gasto") or t.get("impresiones")) else None


CONSTRUCTORES = {
    "search_console": ("Google · Búsqueda orgánica", "Visibilidad en Google", _seccion_sc),
    "ga4": ("Analítica web", "Qué pasa dentro de la web", _seccion_ga4),
    "google_ads": ("Google Ads", "Rendimiento de las campañas", _seccion_ads),
    "meta_ads": ("Meta Ads", "Anuncios en Facebook e Instagram", _seccion_meta),
    "enlaces": ("Enlaces de pago", "Visitas que traen los enlaces", _seccion_enlaces),
}


def construir_secciones(datos: dict, textos: dict | None, acciones_mes: dict | None = None) -> list[dict]:
    textos = textos or {}
    acciones_mes = acciones_mes or {}
    parrafos = [p.strip() for p in (textos.get("resumen") or "").split("\n\n") if p.strip()]
    kpis_resumen = _kpis_resumen(datos)
    secciones = [{"clave": "resumen", "etiqueta": "Resumen", "titulo": "El mes de un vistazo",
                  "kpis": kpis_resumen,
                  "comparativa": comparativa([k for k in kpis_resumen if k.get("variacion") is not None]),
                  "sin_datos": not kpis_resumen and not parrafos
                               and not any("error" in v for v in datos.values()),
                  "destacados": _destacados({k: v for k, v in datos.items() if "error" not in v}),
                  "parrafos": parrafos}]
    for clave, (etiqueta, titulo, constructor) in CONSTRUCTORES.items():
        if clave not in datos:
            continue
        base = {"clave": clave, "etiqueta": etiqueta, "titulo": titulo}
        if "error" in datos[clave]:
            secciones.append({**base, "error": datos[clave]["error"]})
            continue
        try:
            secciones.append({**base, **constructor(datos[clave])})
        except Exception as error:  # datos con forma inesperada: la sección sale como no disponible
            log.warning("fallo al preparar la sección %s: %s", clave, ocultar(f"{type(error).__name__}: {error}"))
            secciones.append({**base, "error": "datos con formato inesperado"})
    realizadas = acciones_mes.get("realizadas") or []
    proximos = acciones_mes.get("proximos") or []
    if realizadas or proximos:  # sin acciones registradas, la sección no sale
        secciones.append({"clave": "acciones", "etiqueta": "Nuestro trabajo",
                          "titulo": "Qué hemos hecho y qué viene",
                          "realizadas": realizadas, "proximos": proximos})
    return secciones


# ---------- HTML y PDF ----------

def _logo_en_linea(cliente: dict) -> str | None:
    """Incrusta el logo como data URI para que el PDF no dependa de rutas locales."""
    ruta = str(cliente.get("logo") or "").strip()
    if not ruta:
        return None
    archivo = Path(ruta) if Path(ruta).is_absolute() else RAIZ / ruta
    if not archivo.is_file():
        log.warning("%s: no encuentro el logo %s", cliente.get("id"), archivo)
        return None
    tipo = mimetypes.guess_type(archivo.name)[0] or "image/png"
    return f"data:{tipo};base64,{base64.b64encode(archivo.read_bytes()).decode()}"


def render_html(cliente: dict, mes: str, datos: dict, textos: dict | None = None,
                acciones_mes: dict | None = None) -> str:
    entorno = Environment(loader=FileSystemLoader(RAIZ / "plantillas"), autoescape=True)
    entorno.filters.update(numero=numero, decimal=decimal, porcentaje=porcentaje, euros=euros)
    anio, m = mes.split("-")
    anterior = mes_anterior(mes)
    web = str(cliente.get("web") or "").strip()
    return entorno.get_template(PLANTILLA_HTML).render(
        cliente=cliente,
        css=(RAIZ / "plantillas" / PLANTILLA_CSS).read_text(encoding="utf-8"),
        css_marca=marca.css_raiz(),
        fuentes_url=marca.url_fuentes(),
        marca=marca.cargar(),
        logo_marca=marca.logo_en_linea(),
        pie_portada=marca.texto(marca.cargar()["pie_portada"]),
        pie_pagina=marca.texto(marca.cargar()["pie_pagina"], cliente=cliente.get("nombre", ""),
                               mes=f"{MESES[int(m) - 1].capitalize()} {anio}"),
        mes_nombre=MESES[int(m) - 1],
        mes_txt=f"{MESES[int(m) - 1].capitalize()} {anio}",
        mes_anterior_nombre=MESES[int(anterior[5:]) - 1],
        mes_anterior_corto=MESES[int(anterior[5:]) - 1][:3].capitalize(),
        web=web.removeprefix("https://").removeprefix("http://").rstrip("/") if len(web) > 8 else "",
        logo=_logo_en_linea(cliente),
        secciones=construir_secciones(datos, textos, acciones_mes),
    )


PERMITIDOS = ("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")


def _solo_fuentes(ruta) -> None:
    """Solo se deja salir a Google Fonts; el resto (incluido cualquier recurso inyectado) se bloquea."""
    url = ruta.request.url
    if url.startswith(PERMITIDOS) or url.startswith("data:"):
        ruta.continue_()
    else:
        log.warning("petición bloqueada al generar el PDF: %s", url[:120])
        ruta.abort()


def html_a_pdf(html: str, destino: Path) -> None:
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(java_script_enabled=False)  # la plantilla no usa JavaScript
        pagina.route("**/*", _solo_fuentes)
        pagina.set_content(html, wait_until="networkidle")
        pagina.evaluate("document.fonts.ready")
        pagina.pdf(path=str(destino), format="A4", print_background=True, prefer_css_page_size=True)
        navegador.close()


def generar(cliente: dict, mes: str, regenerar_resumen: bool = False) -> Path:
    datos = recopilar(cliente, mes)
    acciones_mes = acciones.cargar(cliente["id"], mes)
    texto = None
    if "resumen" in (cliente.get("secciones") or ["resumen"]):
        try:
            texto = resumen.obtener(cliente, mes, datos, acciones_mes, regenerar=regenerar_resumen)
        except Exception as error:  # sin resumen escrito, el informe sale igual
            log.warning("%s: resumen no disponible: %s", cliente["id"],
                        ocultar(f"{type(error).__name__}: {error}"))
    html = render_html(cliente, mes, datos, {"resumen": texto or ""}, acciones_mes)
    carpeta = CARPETA_SALIDA / cliente["id"]
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{mes}.html").write_text(html, encoding="utf-8")  # copia para revisar en el navegador
    destino = carpeta / f"{mes}.pdf"
    html_a_pdf(html, destino)
    return destino
