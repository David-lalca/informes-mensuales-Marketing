"""Marca editable de la agencia: nombre, textos, colores, fuentes y logo.

Se lee config/marca.json; si no existe, config/marca.ejemplo.json (marca neutra). Los campos
que falten toman el valor por defecto. La usan el PDF (portada, pies, colores, gráficos),
el panel (título y colores) y el resumen de Claude (presentación y tono).

Textos con huecos: {nombre}, {descripcion}, {ubicacion} y, en el pie de página, {cliente} y {mes}.
"""

import base64
import copy
import json
import mimetypes
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

RAIZ = Path(__file__).resolve().parents[1]
ARCHIVO = RAIZ / "config" / "marca.json"
EJEMPLO = RAIZ / "config" / "marca.ejemplo.json"

POR_DEFECTO = {
    "nombre": "Mi Agencia",
    "nombre_corto": "MA",
    "producto": "Informes",
    "descripcion": "Marketing digital",
    "ubicacion": "",
    "logo": "",
    "pie_portada": "{nombre} · {descripcion}",
    "pie_pagina": "{nombre} · {cliente} · {mes}",
    "marca_agua": "",
    "colores": {
        "principal": "#1F2933",
        "acento": "#7DD3FC",
        "fondo": "#FFFFFF",
        "fondo_suave": "#F4F6F8",
        "texto_suave": "#8A939C",
        "linea": "#E3E7EB",
    },
    "fuentes": {
        "titulos": "Lora",
        "texto": "Inter",
        "etiquetas": "Roboto Condensed",
        "google_fonts": True,
    },
    "resumen": {
        "presentacion": "Formas parte del equipo de {nombre}, {descripcion}.",
        "tono": "cercano, claro, humano. Un toque de humor suave si encaja, nunca a costa del cliente",
    },
}

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
NOMBRE_FUENTE = re.compile(r"^[A-Za-z0-9 ]{2,60}$")


def _mezclar(base: dict, extra: dict) -> dict:
    resultado = copy.deepcopy(base)
    for clave, valor in (extra or {}).items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = _mezclar(resultado[clave], valor)
        else:
            resultado[clave] = valor
    return resultado


@lru_cache(maxsize=1)
def cargar() -> dict:
    archivo = ARCHIVO if ARCHIVO.is_file() else EJEMPLO
    datos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else {}
    marca = _mezclar(POR_DEFECTO, datos)
    for clave, valor in marca["colores"].items():
        if not HEX.match(str(valor)):
            raise ValueError(f"marca: el color '{clave}' debe ser #RRGGBB")
    for clave in ("titulos", "texto", "etiquetas"):
        if not NOMBRE_FUENTE.match(str(marca["fuentes"][clave])):
            raise ValueError(f"marca: la fuente '{clave}' solo admite letras, números y espacios")
    return marca


def texto(plantilla: str, **extra) -> str:
    """Rellena {nombre}, {descripcion}, {ubicacion} y los huecos extra; quita separadores sobrantes."""
    m = cargar()
    valores = {"nombre": m["nombre"], "descripcion": m["descripcion"], "ubicacion": m["ubicacion"], **extra}
    partes = [p.strip() for p in plantilla.format(**valores).split("·")]
    return " · ".join(p for p in partes if p)


def css_raiz() -> str:
    """Variables CSS (:root) con los colores y fuentes de la marca, para el PDF y el panel."""
    m = cargar()
    c, f = m["colores"], m["fuentes"]
    return (
        ":root {"
        f" --principal: {c['principal']}; --acento: {c['acento']}; --fondo: {c['fondo']};"
        f" --fondo-suave: {c['fondo_suave']}; --texto-suave: {c['texto_suave']}; --linea: {c['linea']};"
        f' --f-titulo: "{f["titulos"]}", Georgia, serif;'
        f' --f-texto: "{f["texto"]}", Calibri, "Segoe UI", Arial, sans-serif;'
        f' --f-etiqueta: "{f["etiquetas"]}", "Arial Narrow", Arial, sans-serif;'
        " }"
    )


def url_fuentes() -> str | None:
    """Dirección de Google Fonts para las tres fuentes (None si google_fonts es false)."""
    f = cargar()["fuentes"]
    if not f.get("google_fonts"):
        return None
    familias = [
        f"family={quote_plus(f['etiquetas'])}:wght@700;800",
        f"family={quote_plus(f['texto'])}:wght@400;500;600",
        f"family={quote_plus(f['titulos'])}:ital,wght@0,600;1,600",
    ]
    return "https://fonts.googleapis.com/css2?" + "&".join(familias) + "&display=swap"


def logo_en_linea() -> str | None:
    """Logo de la agencia como data URI (el PDF no depende de rutas locales)."""
    ruta = str(cargar().get("logo") or "").strip()
    if not ruta:
        return None
    archivo = Path(ruta) if Path(ruta).is_absolute() else RAIZ / ruta
    if not archivo.is_file():
        return None
    tipo = mimetypes.guess_type(archivo.name)[0] or "image/png"
    return f"data:{tipo};base64,{base64.b64encode(archivo.read_bytes()).decode()}"
