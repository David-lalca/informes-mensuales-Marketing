"""GA4: usuarios, sesiones, sesiones con interacción, conversiones, canales, páginas y evolución diaria."""

from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange,
    Dimension,
    Metric,
    OrderBy,
    RunReportRequest,
)

from fuentes.comun import comparar, credenciales_servicio, mes_anterior, rango_mes

SCOPES = ["https://www.googleapis.com/auth/analytics.readonly"]
TOP = 10

# Nombre en la API -> nombre en el informe. GA4 llama "keyEvents" a las conversiones.
METRICAS = {
    "totalUsers": "usuarios",
    "newUsers": "usuarios_nuevos",
    "sessions": "sesiones",
    "engagedSessions": "sesiones_interaccion",
    "engagementRate": "tasa_interaccion",
    "keyEvents": "conversiones",
}


def _cliente():
    return BetaAnalyticsDataClient(credentials=credenciales_servicio(SCOPES), transport="rest")


def _informe(ga, propiedad: str, mes: str, metricas: list[str], dimension: str | None = None,
             orden: str | None = None, limite: int = 0) -> list[dict]:
    inicio, fin = rango_mes(mes)
    peticion = RunReportRequest(
        property=f"properties/{propiedad}",
        date_ranges=[DateRange(start_date=inicio, end_date=fin)],
        metrics=[Metric(name=m) for m in metricas],
        dimensions=[Dimension(name=dimension)] if dimension else [],
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name=orden), desc=True)] if orden else [],
        limit=limite,
    )
    filas = []
    for r in ga.run_report(peticion).rows:
        fila = {METRICAS.get(m, m): float(v.value) for m, v in zip(metricas, r.metric_values)}
        if dimension:
            fila[dimension] = r.dimension_values[0].value
        filas.append(fila)
    return filas


def _totales(ga, propiedad: str, mes: str) -> dict:
    filas = _informe(ga, propiedad, mes, list(METRICAS))
    datos = filas[0] if filas else {v: 0.0 for v in METRICAS.values()}
    datos["tasa_interaccion"] = round(datos["tasa_interaccion"] * 100, 1)
    return {k: (v if k == "tasa_interaccion" else int(v)) for k, v in datos.items()}


def obtener(cliente: dict, mes: str) -> dict | None:
    propiedad = str(cliente.get("ga4_property_id") or "").strip()
    if not propiedad:
        return None
    ga = _cliente()
    anterior = mes_anterior(mes)

    canales = _informe(ga, propiedad, mes, ["sessions", "totalUsers", "keyEvents"],
                       "sessionDefaultChannelGroup", "sessions")
    paginas = _informe(ga, propiedad, mes, ["screenPageViews", "totalUsers"],
                       "pagePath", "screenPageViews", TOP)
    dispositivos = _informe(ga, propiedad, mes, ["sessions"], "deviceCategory", "sessions")

    return {
        "propiedad": propiedad,
        "totales": comparar(_totales(ga, propiedad, mes), _totales(ga, propiedad, anterior)),
        "canales": [
            {"canal": c["sessionDefaultChannelGroup"], "sesiones": int(c["sesiones"]),
             "usuarios": int(c["usuarios"]), "conversiones": int(c["conversiones"])}
            for c in canales
        ],
        "top_paginas": [
            {"pagina": p["pagePath"], "vistas": int(p["screenPageViews"]), "usuarios": int(p["usuarios"])}
            for p in paginas
        ],
        "dispositivos": [
            {"dispositivo": d["deviceCategory"], "sesiones": int(d["sesiones"])} for d in dispositivos
        ],
        "evolucion": _evolucion(ga, propiedad, mes),
        "evolucion_anterior": _evolucion(ga, propiedad, anterior),
    }


def _evolucion(ga, propiedad: str, mes: str) -> list[dict]:
    filas = _informe(ga, propiedad, mes, ["sessions", "totalUsers"], "date")
    return sorted(
        ({"fecha": f"{e['date'][:4]}-{e['date'][4:6]}-{e['date'][6:]}",
          "sesiones": int(e["sesiones"]), "usuarios": int(e["usuarios"])} for e in filas),
        key=lambda e: e["fecha"],
    )
