"""Google Ads (solo lectura, GAQL SearchStream): gasto, impresiones, clics, CTR, CPC, conversiones y coste por conversión.

Nunca se usan operaciones de escritura (mutate).
"""

import json
import os

from google.ads.googleads.client import GoogleAdsClient

from fuentes.comun import comparar, mes_anterior, preparar_grpc, rango_mes

CONSULTA_CAMPANAS = """
    SELECT campaign.name, campaign.status,
           metrics.cost_micros, metrics.impressions, metrics.clicks, metrics.conversions
    FROM campaign
    WHERE segments.date BETWEEN '{inicio}' AND '{fin}' AND metrics.impressions > 0
"""

CONSULTA_DIARIA = """
    SELECT segments.date, metrics.cost_micros, metrics.impressions, metrics.clicks, metrics.conversions
    FROM customer
    WHERE segments.date BETWEEN '{inicio}' AND '{fin}'
"""


def _cliente() -> GoogleAdsClient:
    preparar_grpc()
    with open(os.environ["GOOGLE_OAUTH_CLIENT_FILE"], encoding="utf-8") as f:
        oauth = json.load(f)["installed"]
    return GoogleAdsClient.load_from_dict({
        "developer_token": os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "client_id": oauth["client_id"],
        "client_secret": oauth["client_secret"],
        "login_customer_id": os.environ["GOOGLE_ADS_LOGIN_CUSTOMER_ID"].replace("-", ""),
        "use_proto_plus": True,
    })


def _consultar(ads: GoogleAdsClient, cuenta: str, plantilla: str, mes: str) -> list:
    inicio, fin = rango_mes(mes)
    servicio = ads.get_service("GoogleAdsService")
    filas = []
    for lote in servicio.search_stream(customer_id=cuenta, query=plantilla.format(inicio=inicio, fin=fin)):
        filas.extend(lote.results)
    return filas


def _metricas(coste: float, impresiones: int, clics: int, conversiones: float) -> dict:
    return {
        "gasto": round(coste, 2),
        "impresiones": impresiones,
        "clics": clics,
        "ctr": round(clics / impresiones * 100, 2) if impresiones else 0.0,
        "cpc": round(coste / clics, 2) if clics else 0.0,
        "conversiones": round(conversiones, 1),
        "coste_conversion": round(coste / conversiones, 2) if conversiones else 0.0,
    }


def _de_fila(m) -> dict:
    return _metricas(m.cost_micros / 1_000_000, m.impressions, m.clicks, m.conversions)


def _totales(campanas: list[dict]) -> dict:
    return _metricas(
        sum(c["gasto"] for c in campanas),
        sum(c["impresiones"] for c in campanas),
        sum(c["clics"] for c in campanas),
        sum(c["conversiones"] for c in campanas),
    )


def _campanas(ads, cuenta: str, mes: str) -> list[dict]:
    filas = _consultar(ads, cuenta, CONSULTA_CAMPANAS, mes)
    campanas = [
        {"campana": r.campaign.name, "estado": r.campaign.status.name, **_de_fila(r.metrics)} for r in filas
    ]
    return sorted(campanas, key=lambda c: c["gasto"], reverse=True)


def obtener(cliente: dict, mes: str) -> dict | None:
    cuenta = str(cliente.get("google_ads_customer_id") or "").replace("-", "").strip()
    if not cuenta:
        return None
    ads = _cliente()
    actuales = _campanas(ads, cuenta, mes)
    anteriores = _campanas(ads, cuenta, mes_anterior(mes))

    return {
        "cuenta": cuenta,
        "totales": comparar(_totales(actuales), _totales(anteriores)),
        "campanas": actuales,
        "evolucion": _evolucion(ads, cuenta, mes),
        "evolucion_anterior": _evolucion(ads, cuenta, mes_anterior(mes)),
    }


def _evolucion(ads, cuenta: str, mes: str) -> list[dict]:
    return sorted(
        ({"fecha": r.segments.date, **_de_fila(r.metrics)}
         for r in _consultar(ads, cuenta, CONSULTA_DIARIA, mes)),
        key=lambda e: e["fecha"],
    )
