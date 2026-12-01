"""Resumen breve del mes con la API de Claude.

El texto se guarda en acciones/<cliente>/<AAAA-MM>_resumen.txt para que el equipo lo revise
y lo edite. Si ese archivo ya existe se reutiliza tal cual (no se pisa lo revisado), salvo
que se pida regenerarlo. La presentación y el tono salen de config/marca.json; el modelo,
de CLAUDE_MODELO en .env.
"""

import json
import os
import logging
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

import acciones
import marca
from fuentes.comun import mes_anterior  # también aplica truststore y carga .env

MODELO = os.environ.get("CLAUDE_MODELO") or "claude-opus-5-5"
log = logging.getLogger("resumen")

MESES = acciones.MESES

INSTRUCCIONES = """{presentacion} \
Escribes el resumen que abre el informe mensual de un cliente.

El informe es muy visual: el cliente ya ve todas las cifras en gráficos. Tu resumen es solo la idea principal del mes.

Reglas:
- Máximo 3 frases y unas 60 palabras en total.
- Tono: {tono}.
- Trata al cliente de {tratamiento}.
- Lenguaje sencillo, como el del informe: "clics desde Google", "personas", "visitas", "conversiones". \
Nada de jerga (CTR, sesiones, KPI, engagement) ni frases corporativas vacías.
- Usa solo cifras que aparezcan en los datos. No calcules cifras nuevas ni inventes causas: \
si una métrica baja, dilo con naturalidad y sin dramatizar. Solo puedes relacionar resultados con las acciones realizadas que se indiquen.
- En "posicion_media", un número más bajo es mejor.
- En "meta_ads" no hay datos del mes anterior: no digas si sube o baja.
- No uses nunca el guion largo. Usa comas o puntos."""


class Resumen(BaseModel):
    resumen: str = Field(description="Resumen del mes: 2 o 3 frases, unas 60 palabras como máximo.")


def ruta(cliente_id: str, mes: str) -> Path:
    return acciones.CARPETA / cliente_id / f"{mes}_resumen.txt"


def leer(cliente_id: str, mes: str) -> str:
    archivo = ruta(cliente_id, mes)
    return archivo.read_text(encoding="utf-8-sig").strip() if archivo.exists() else ""


def guardar(cliente_id: str, mes: str, texto: str) -> None:
    """Guarda el texto revisado por el equipo. Vacío = se borra y se volverá a generar."""
    archivo = ruta(cliente_id, mes)
    texto = texto.replace("\u2014", ",").strip()
    if not texto:
        archivo.unlink(missing_ok=True)
        return
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(texto + "\n", encoding="utf-8")


def _metricas(totales: dict, nombres: dict) -> dict:
    return {
        nombre: {"este_mes": totales["actual"][clave], "mes_anterior": totales["anterior"][clave],
                 "variacion_pct": totales["variacion"][clave]}
        for clave, nombre in nombres.items()
    }


def _datos_para_claude(cliente: dict, mes: str, datos: dict, acciones_mes: dict) -> dict:
    anio, m = mes.split("-")
    contexto = {
        "cliente": cliente.get("nombre"),
        "mes": f"{MESES[int(m) - 1]} {anio}",
        "comparado_con": MESES[int(mes_anterior(mes)[5:]) - 1],
    }
    sc = datos.get("search_console")
    if sc and "error" not in sc:
        contexto["google"] = _metricas(sc["totales"], {
            "clics": "clics_desde_google", "impresiones": "veces_que_aparece",
            "posicion": "posicion_media"})
        contexto["google"]["busqueda_estrella"] = (sc["top_consultas"] or [{}])[0].get("consulta")
    ga = datos.get("ga4")
    if ga and "error" not in ga:
        contexto["web"] = _metricas(ga["totales"], {
            "usuarios": "personas", "sesiones": "visitas", "conversiones": "conversiones"})
        if ga.get("canales"):
            contexto["web"]["canal_principal"] = ga["canales"][0]["canal"]
    ads = datos.get("google_ads")
    if ads and "error" not in ads and ads.get("campanas"):
        contexto["google_ads"] = _metricas(ads["totales"], {
            "gasto": "inversion_euros", "clics": "clics", "conversiones": "conversiones",
            "coste_conversion": "coste_por_conversion_euros"})
    meta = datos.get("meta_ads")
    if meta and "error" not in meta:
        t = meta.get("totales", {})
        if t.get("gasto") or t.get("impresiones"):
            tipos = {c.get("tipo_resultado") for c in meta.get("campanas", []) if c.get("tipo_resultado")}
            contexto["meta_ads"] = {
                "nota": "anuncios en Facebook e Instagram; sin comparación con el mes anterior",
                "inversion": f"{t.get('gasto', 0):,.2f} €".replace(",", "_").replace(".", ",").replace("_", "."), "personas_alcanzadas": t.get("alcance"),
                "clics_en_el_enlace": t.get("clics_enlace"), "resultados": t.get("resultados"),
                "tipo_de_resultado": "visitas a la página" if tipos <= {"Omni landing page view", "Landing page view"} and tipos else "resultados",
                "campanas": [c.get("nombre") for c in sorted(meta.get("campanas", []), key=lambda c: -c.get("gasto", 0))],
            }
    if acciones_mes.get("realizadas"):
        contexto["acciones_realizadas"] = acciones_mes["realizadas"]
    return contexto


def generar(cliente: dict, mes: str, datos: dict, acciones_mes: dict) -> str | None:
    tratamiento = "usted" if str(cliente.get("tratamiento", "tu")).lower() == "usted" else "tú"
    contexto = _datos_para_claude(cliente, mes, datos, acciones_mes)
    if not any(k in contexto for k in ("google", "web", "google_ads", "meta_ads")):
        return None

    respuesta = anthropic.Anthropic().beta.messages.parse(
        model=MODELO,
        max_tokens=8000,
        system=INSTRUCCIONES.format(presentacion=marca.texto(marca.cargar()["resumen"]["presentacion"]),
                                    tono=marca.cargar()["resumen"]["tono"].rstrip("."), tratamiento=tratamiento),
        messages=[{"role": "user", "content": "Datos del mes:\n" + json.dumps(contexto, ensure_ascii=False, indent=1)}],
        output_format=Resumen,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if respuesta.stop_reason == "refusal" or not respuesta.parsed_output:
        log.warning("%s: Claude no ha devuelto resumen (%s)", cliente["id"], respuesta.stop_reason)
        return None
    return respuesta.parsed_output.resumen.replace("\u2014", ",").strip()


def obtener(cliente: dict, mes: str, datos: dict, acciones_mes: dict, regenerar: bool = False) -> str | None:
    """Devuelve el resumen revisado si existe; si no (o si se pide), lo genera y lo guarda."""
    archivo = ruta(cliente["id"], mes)
    if archivo.exists() and not regenerar:
        return archivo.read_text(encoding="utf-8-sig").strip() or None
    try:
        texto = generar(cliente, mes, datos, acciones_mes)
    except anthropic.APIError as error:
        log.warning("%s: no se pudo generar el resumen: %s", cliente["id"], error)
        return None
    if texto:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto + "\n", encoding="utf-8")
    return texto
