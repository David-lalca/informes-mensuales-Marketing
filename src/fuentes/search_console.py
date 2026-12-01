"""Search Console: clics, impresiones, CTR y posición media, evolución diaria, top consultas y páginas."""

from googleapiclient.discovery import build

from fuentes.comun import comparar, credenciales_servicio, mes_anterior, rango_mes

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
TOP = 10


def _servicio():
    return build("searchconsole", "v1", credentials=credenciales_servicio(SCOPES), cache_discovery=False)


def _consulta(sc, propiedad: str, mes: str, dimensiones: list[str], limite: int = TOP) -> list[dict]:
    inicio, fin = rango_mes(mes)
    cuerpo = {
        "startDate": inicio,
        "endDate": fin,
        "dimensions": dimensiones,
        "rowLimit": limite,
        "dataState": "all",  # incluye los últimos días aunque aún no sean definitivos
    }
    return sc.searchanalytics().query(siteUrl=propiedad, body=cuerpo).execute().get("rows", [])


def _fila(r: dict) -> dict:
    return {
        "clics": int(r.get("clicks", 0)),
        "impresiones": int(r.get("impressions", 0)),
        "ctr": round(r.get("ctr", 0) * 100, 2),
        "posicion": round(r.get("position", 0), 1),
    }


def _totales(sc, propiedad: str, mes: str) -> dict:
    filas = _consulta(sc, propiedad, mes, [], 1)
    return _fila(filas[0]) if filas else _fila({})


def _evolucion(sc, propiedad: str, mes: str) -> list[dict]:
    return [{"fecha": r["keys"][0], **_fila(r)} for r in _consulta(sc, propiedad, mes, ["date"], 31)]


def obtener(cliente: dict, mes: str) -> dict | None:
    propiedad = str(cliente.get("search_console") or "").strip()
    if not propiedad:
        return None
    sc = _servicio()
    anterior = mes_anterior(mes)

    return {
        "propiedad": propiedad,
        "totales": comparar(_totales(sc, propiedad, mes), _totales(sc, propiedad, anterior)),
        "evolucion": _evolucion(sc, propiedad, mes),
        "evolucion_anterior": _evolucion(sc, propiedad, anterior),
        "top_consultas": [
            {"consulta": r["keys"][0], **_fila(r)} for r in _consulta(sc, propiedad, mes, ["query"])
        ],
        "top_paginas": [
            {"pagina": r["keys"][0], **_fila(r)} for r in _consulta(sc, propiedad, mes, ["page"])
        ],
    }
