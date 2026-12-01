"""Meta Ads (Marketing API, Insights), solo lectura.

Extrae gasto, alcance, impresiones, clics en el enlace, resultados y coste por resultado
por campaña de un mes y lo guarda en salida/<cliente>/<AAAA-MM>-meta.json (lo lee informe.py).

Solo se hacen peticiones GET. El token (META_TOKEN en .env, permiso ads_read) va en la cabecera
Authorization y nunca se escribe en URLs, registros ni mensajes de error.
Sin --cliente procesa todos los clientes activos y omite sin error los que no tienen
meta_ads_account_id. Un fallo en un cliente no detiene a los demás.

Uso:
    cd src && python -m fuentes.meta_api --mes 2026-11
    cd src && python -m fuentes.meta_api --mes 2026-11 --cliente cliente-demo
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path

import requests

from fuentes.comun import RAIZ, rango_mes

log = logging.getLogger(__name__)

VERSION_API = os.environ.get("META_API_VERSION", "v24.0")
BASE = f"https://graph.facebook.com/{VERSION_API}"
CARPETA_SALIDA = RAIZ / "salida"

# optimization_goal del conjunto de anuncios -> (action_type de Meta, tipo_resultado del JSON)
RESULTADO_POR_OBJETIVO = {
    "LANDING_PAGE_VIEWS": ("landing_page_view", "Omni landing page view"),
    "LINK_CLICKS": ("link_click", "Link click"),
    "LEAD_GENERATION": ("lead", "Lead"),
    "QUALITY_LEAD": ("lead", "Lead"),
    "POST_ENGAGEMENT": ("post_engagement", "Post engagement"),
}
CAMPOS = "campaign_id,campaign_name,objective,spend,reach,impressions,inline_link_clicks,actions"


class ErrorMeta(RuntimeError):
    pass


def _get(ruta: str, params: dict) -> list[dict]:
    """GET paginado con el cursor 'after' (las URLs 'next' de Meta llevan el token: no se usan)."""
    token = os.environ.get("META_TOKEN", "").strip()
    if not token:
        raise ErrorMeta("falta META_TOKEN en .env")
    cabeceras = {"Authorization": f"Bearer {token}"}
    filas, params = [], dict(params, limit=500)
    while True:
        try:
            r = requests.get(f"{BASE}/{ruta}", params=params, headers=cabeceras, timeout=60)
        except requests.RequestException as error:
            raise ErrorMeta(f"sin conexión con Meta ({type(error).__name__})") from None
        cuerpo = r.json() if r.headers.get("content-type", "").startswith(("application/json", "text/javascript")) else {}
        if r.status_code != 200 or "error" in cuerpo:
            e = cuerpo.get("error", {})
            raise ErrorMeta(f"Meta {r.status_code}: {e.get('message', 'error')} (código {e.get('code')})")
        filas.extend(cuerpo.get("data", []))
        siguiente = cuerpo.get("paging", {}).get("cursors", {}).get("after")
        if not siguiente or "next" not in cuerpo.get("paging", {}):
            return filas
        params["after"] = siguiente


def _insights(cuenta: str, inicio: str, fin: str, nivel: str, diario: bool = False) -> list[dict]:
    params = {
        "level": nivel,
        "fields": CAMPOS if nivel == "campaign" else "spend,reach,impressions,inline_link_clicks",
        "time_range": json.dumps({"since": inicio, "until": fin}),
    }
    if diario:
        params["time_increment"] = 1
    return _get(f"{cuenta}/insights", params)


def _tipo_resultado(cuenta: str) -> dict:
    """campaign_id -> (action_type, tipo_resultado) según el objetivo de optimización de sus conjuntos."""
    campanas = _get(f"{cuenta}/campaigns", {"fields": "id,adsets.limit(50){optimization_goal}"})
    tipos = {}
    for c in campanas:
        metas = {a.get("optimization_goal") for a in c.get("adsets", {}).get("data", [])}
        metas.discard(None)
        if len(metas) == 1:
            tipos[c["id"]] = RESULTADO_POR_OBJETIVO.get(metas.pop(), (None, None))
    return tipos


def _accion(fila: dict, tipo: str | None) -> int:
    if not tipo:
        return 0
    valores = {a["action_type"]: float(a["value"]) for a in fila.get("actions", [])}
    # Ads Manager muestra la versión "omni" cuando existe (web + app)
    return int(round(valores.get(f"omni_{tipo}", valores.get(tipo, 0))))


def _metricas(fila: dict) -> dict:
    return {
        "gasto": round(float(fila.get("spend", 0)), 2),
        "alcance": int(fila.get("reach", 0)),
        "impresiones": int(fila.get("impressions", 0)),
        "clics_enlace": int(fila.get("inline_link_clicks", 0)),
    }


def obtener(cuenta: str, mes: str) -> dict:
    cuenta = cuenta if cuenta.startswith("act_") else f"act_{cuenta}"
    inicio, fin = rango_mes(mes)
    tipos = _tipo_resultado(cuenta)

    campanas = []
    for f in _insights(cuenta, inicio, fin, "campaign"):
        accion, tipo = tipos.get(f["campaign_id"], (None, None))
        m = _metricas(f)
        m["resultados"] = _accion(f, accion)
        campanas.append({
            "id": f["campaign_id"], "nombre": f["campaign_name"], "objetivo": f.get("objective", ""),
            **m,
            "coste_por_resultado": round(m["gasto"] / m["resultados"], 2) if m["resultados"] else None,
            "tipo_resultado": tipo,
        })

    total = _insights(cuenta, inicio, fin, "account")
    totales = _metricas(total[0]) if total else _metricas({})
    totales["resultados"] = sum(c["resultados"] for c in campanas)

    por_dia_campana = []
    for f in _insights(cuenta, inicio, fin, "campaign", diario=True):
        accion, _ = tipos.get(f["campaign_id"], (None, None))
        m = _metricas(f)
        m.pop("alcance")
        if m["impresiones"] or m["gasto"]:
            por_dia_campana.append({"fecha": f["date_start"], "campana_id": f["campaign_id"],
                                    **m, "resultados": _accion(f, accion)})

    cuenta_dia = {f["date_start"]: _metricas(f) for f in _insights(cuenta, inicio, fin, "account", diario=True)}
    dias = []
    for n in range(1, int(fin[8:10]) + 1):
        fecha = f"{mes}-{n:02d}"
        d = cuenta_dia.get(fecha, _metricas({}))
        d["resultados"] = sum(x["resultados"] for x in por_dia_campana if x["fecha"] == fecha)
        dias.append({"fecha": fecha, **d})

    return {
        "fuente": f"Meta Marketing API ({VERSION_API})",
        "cuenta_meta_ads": cuenta,
        "fecha_extraccion": datetime.now().astimezone().isoformat(timespec="seconds"),
        "periodo": {"desde": inicio, "hasta": fin},
        "notas": [
            "Alcance total = alcance único de la cuenta en el mes (no es la suma de campañas).",
            "Alcance por día = alcance diario de la cuenta. En campanas_por_dia no se incluye alcance.",
            "Resultados según el objetivo de optimización de cada campaña (versión omni si existe).",
        ],
        "totales": totales,
        "campanas": campanas,
        "dias": dias,
        "campanas_por_dia": por_dia_campana,
    }


def extraer(cliente: dict, mes: str) -> Path | None:
    """Guarda salida/<cliente>/<mes>-meta.json. Sin cuenta configurada: None.
    Si ya había un JSON de otra fuente (Metricool), se conserva como <mes>-meta_metricool.json."""
    cuenta = str(cliente.get("meta_ads_account_id") or "").strip()
    if not cuenta:
        return None
    datos = obtener(cuenta, mes)
    datos = {"cliente": cliente["id"], **datos}
    carpeta = CARPETA_SALIDA / cliente["id"]
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{mes}-meta.json"
    if destino.is_file():
        try:
            previo = json.loads(destino.read_text(encoding="utf-8"))
        except ValueError:
            previo = {}
        copia = carpeta / f"{mes}-meta_metricool.json"
        if "Metricool" in str(previo.get("fuente", "")) and not copia.exists():
            destino.replace(copia)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return destino


def extraer_todos(clientes: list[dict], mes: str) -> dict:
    """id -> ruta del JSON, None (sin Meta) o texto del error."""
    resultado = {}
    for cliente in clientes:
        try:
            resultado[cliente["id"]] = extraer(cliente, mes)
        except Exception as error:
            log.warning("%s: Meta Ads no extraído: %s", cliente["id"], error)
            resultado[cliente["id"]] = f"{type(error).__name__}: {error}"
    return resultado


if __name__ == "__main__":
    import argparse
    import sys

    sys.path.insert(0, str(RAIZ / "src"))
    from clientes import cargar_cliente, cargar_clientes

    p = argparse.ArgumentParser()
    p.add_argument("--mes", required=True)
    p.add_argument("--cliente", help="id del cliente; sin él, todos los activos del panel")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    clientes = [cargar_cliente(a.cliente)] if a.cliente else cargar_clientes(solo_activos=True)
    errores = 0
    for cid, r in extraer_todos(clientes, a.mes).items():
        if r is None:
            print(f"{cid}: sin cuenta de Meta, omitido")
        elif isinstance(r, str):
            errores += 1
            print(f"{cid}: ERROR {r}")
        else:
            t = json.loads(r.read_text(encoding="utf-8"))["totales"]
            print(f"{cid}: {r.name} | gasto {t['gasto']} | alcance {t['alcance']} | "
                  f"impresiones {t['impresiones']} | clics {t['clics_enlace']} | resultados {t['resultados']}")
    sys.exit(1 if errores else 0)
