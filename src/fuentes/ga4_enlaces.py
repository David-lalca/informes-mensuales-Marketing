"""GA4 por enlace de pago: sesiones con medio 'referral' y fuente = dominio del enlace.

Por cada enlace se pide en una sola consulta:
  - mes: desde el día 1 del mes (o la fecha de alta, si es posterior) hasta el último día del mes.
  - acumulado: desde la fecha de alta hasta el último día del mes (el informe es reproducible).
La fuente coincide con el dominio exacto o con cualquier subdominio (www., m., l., ...).
Los enlaces dados de alta después del mes no entran en ese informe.
"""

from datetime import date

from google.analytics.data_v1beta.types import (
    DateRange,
    Filter,
    FilterExpression,
    FilterExpressionList,
    Metric,
    RunReportRequest,
)

from fuentes.comun import rango_mes
from fuentes.ga4 import _cliente

METRICAS = {
    "sessions": "sesiones",
    "totalUsers": "usuarios",
    "engagedSessions": "sesiones_interaccion",
    "averageSessionDuration": "duracion_media",
    "keyEvents": "eventos_clave",
}
VACIO = {v: 0 for v in METRICAS.values()}


def _filtro(dominio: str) -> FilterExpression:
    def texto(campo, valor, tipo=Filter.StringFilter.MatchType.EXACT):
        return FilterExpression(filter=Filter(field_name=campo, string_filter=Filter.StringFilter(
            value=valor, match_type=tipo, case_sensitive=False)))

    fuente = FilterExpression(or_group=FilterExpressionList(expressions=[
        texto("sessionSource", dominio),
        texto("sessionSource", "." + dominio, Filter.StringFilter.MatchType.ENDS_WITH),
    ]))
    return FilterExpression(and_group=FilterExpressionList(expressions=[texto("sessionMedium", "referral"), fuente]))


def _consulta(ga, propiedad: str, dominio: str, rangos: dict[str, tuple[str, str]]) -> dict[str, dict]:
    nombres = list(rangos)
    respuesta = ga.run_report(RunReportRequest(
        property=f"properties/{propiedad}",
        date_ranges=[DateRange(start_date=a, end_date=b, name=n) for n, (a, b) in rangos.items()],
        metrics=[Metric(name=m) for m in METRICAS],
        dimension_filter=_filtro(dominio),
    ))
    resultado = {n: dict(VACIO) for n in nombres}
    for fila in respuesta.rows:
        # con varios rangos, GA4 añade la dimensión 'dateRange' con el nombre del rango
        nombre = fila.dimension_values[0].value if fila.dimension_values else nombres[0]
        valores = {METRICAS[m]: float(v.value) for m, v in zip(METRICAS, fila.metric_values)}
        resultado[nombre] = {k: (round(v, 1) if k == "duracion_media" else int(v)) for k, v in valores.items()}
    return resultado


def obtener(cliente: dict, mes: str, lista: list[dict]) -> dict | None:
    """None si no hay enlaces que mostrar en ese mes. Sin GA4: error (la sección lo indica)."""
    inicio_mes, fin_mes = rango_mes(mes)
    vigentes = [e for e in lista if e["fecha_alta"] <= fin_mes]
    if not vigentes:
        return None
    propiedad = str(cliente.get("ga4_property_id") or "").strip()
    if not propiedad:
        raise ValueError("el cliente no tiene propiedad de GA4 configurada")
    ga = _cliente()
    hasta = min(fin_mes, date.today().isoformat())
    filas = []
    for e in vigentes:
        rangos = {"mes": (max(inicio_mes, e["fecha_alta"]), hasta),
                  "acumulado": (e["fecha_alta"], hasta)}
        if rangos["mes"][0] > hasta:  # alta hoy mismo en el mes en curso: aún no hay datos
            datos = {"mes": dict(VACIO), "acumulado": dict(VACIO)}
        else:
            datos = _consulta(ga, propiedad, e["dominio"], rangos)
        filas.append({**e, "mes": datos["mes"], "acumulado": datos["acumulado"]})
    return {"propiedad": propiedad, "mes": mes, "hasta": hasta, "enlaces": filas}
