"""Enlaces de pago (linkbuilding) de cada cliente: clientes/<cliente>-enlaces.json.

El archivo es una lista de enlaces con los campos:
    dominio      dominio donde está colocado el enlace (obligatorio)
    url_origen   página exacta donde está el enlace (opcional, debe ser de ese dominio)
    url_destino  página de la web del cliente a la que apunta (obligatorio)
    fecha_alta   AAAA-MM-DD (obligatorio, no futura)
    coste        euros, 0 si es gratuito
    notas        texto libre (opcional)

Un enlace se identifica por (dominio, url_destino): no puede haber dos iguales.
"""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from clientes import CARPETA_CLIENTES

CAMPOS = ("dominio", "url_origen", "url_destino", "fecha_alta", "coste", "notas")
MAX_NOTAS = 500
_DOMINIO = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


class ErrorEnlaces(ValueError):
    """Errores de validación, uno por línea, listos para mostrar."""

    def __init__(self, errores: list[str]):
        super().__init__("\n".join(errores))
        self.errores = errores


def ruta(cliente_id: str) -> Path:
    return CARPETA_CLIENTES / f"{cliente_id}-enlaces.json"


# ---------- Normalización ----------

def normalizar_dominio(valor: str) -> str:
    """'https://www.Example.com/blog' -> 'example.com'."""
    texto = (valor or "").strip().lower()
    if "://" not in texto:
        texto = "//" + texto
    host = (urlparse(texto).hostname or "").rstrip(".")
    return host.removeprefix("www.")


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _es_url(valor: str) -> bool:
    p = urlparse(valor)
    return p.scheme in ("http", "https") and bool(p.hostname)


def _clave_destino(url: str) -> str:
    """Para comparar destinos: sin protocolo, sin www, sin barra final, sin mayúsculas en el host."""
    p = urlparse(url.strip())
    ruta_url = p.path.rstrip("/") or "/"
    return f"{_host(url)}{ruta_url}{'?' + p.query if p.query else ''}"


def clave(enlace: dict) -> tuple[str, str]:
    return enlace["dominio"], _clave_destino(enlace["url_destino"])


def pertenece(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


# ---------- Validación ----------

def validar(bruto: dict, web_cliente: str = "") -> dict:
    """Devuelve el enlace limpio o lanza ErrorEnlaces con todos los fallos."""
    errores = []
    dominio = normalizar_dominio(str(bruto.get("dominio") or ""))
    if not dominio:
        errores.append("Falta el dominio donde está el enlace.")
    elif not _DOMINIO.match(dominio):
        errores.append(f"El dominio '{bruto.get('dominio')}' no es válido (ejemplo: periodico.example.org).")

    url_origen = str(bruto.get("url_origen") or "").strip()
    if url_origen:
        if not _es_url(url_origen):
            errores.append("La página de origen debe ser una URL completa (https://...).")
        elif dominio and not pertenece(_host(url_origen), dominio):
            errores.append(f"La página de origen no está en el dominio {dominio}.")

    url_destino = str(bruto.get("url_destino") or "").strip()
    if not url_destino:
        errores.append("Falta la página de destino (la de la web del cliente).")
    elif not _es_url(url_destino):
        errores.append("La página de destino debe ser una URL completa (https://...).")
    elif web_cliente and _es_url(web_cliente) and not pertenece(_host(url_destino), _host(web_cliente)):
        errores.append(f"La página de destino no es de la web del cliente ({_host(web_cliente)}).")

    fecha_txt = str(bruto.get("fecha_alta") or "").strip()
    try:
        fecha = date.fromisoformat(fecha_txt)
        if fecha > date.today():
            errores.append("La fecha de alta no puede ser futura.")
    except ValueError:
        errores.append("La fecha de alta debe tener el formato AAAA-MM-DD.")

    coste_txt = str(bruto.get("coste") if bruto.get("coste") is not None else "").strip().replace("€", "")
    coste_txt = coste_txt.replace(" ", "")
    if "," in coste_txt:  # 1.250,50 -> 1250.50
        coste_txt = coste_txt.replace(".", "").replace(",", ".")
    try:
        coste = round(float(coste_txt or "0"), 2)
        if coste < 0:
            errores.append("El coste no puede ser negativo (0 si es gratuito).")
    except ValueError:
        coste = 0.0
        errores.append("El coste debe ser un número en euros (0 si es gratuito).")

    notas = str(bruto.get("notas") or "").strip()
    if len(notas) > MAX_NOTAS:
        errores.append(f"Las notas no pueden pasar de {MAX_NOTAS} caracteres.")

    if errores:
        raise ErrorEnlaces(errores)
    return {"dominio": dominio, "url_origen": url_origen, "url_destino": url_destino,
            "fecha_alta": fecha_txt, "coste": coste, "notas": notas}


def validar_lista(lista, web_cliente: str = "") -> list[dict]:
    if not isinstance(lista, list):
        raise ErrorEnlaces(["El archivo de enlaces debe contener una lista."])
    limpios, errores, vistos = [], [], set()
    for n, bruto in enumerate(lista, 1):
        if not isinstance(bruto, dict):
            errores.append(f"Enlace {n}: no es un objeto.")
            continue
        try:
            enlace = validar(bruto, web_cliente)
        except ErrorEnlaces as error:
            errores += [f"Enlace {n}: {e}" for e in error.errores]
            continue
        if clave(enlace) in vistos:
            errores.append(f"Enlace {n}: duplicado ({enlace['dominio']} -> {enlace['url_destino']}).")
            continue
        vistos.add(clave(enlace))
        limpios.append(enlace)
    if errores:
        raise ErrorEnlaces(errores)
    return limpios


# ---------- Lectura y escritura ----------

def cargar(cliente_id: str) -> list[dict]:
    """Lista validada. Sin archivo: lista vacía. Archivo con errores: ErrorEnlaces.

    No comprueba que el destino sea de la web del cliente (eso solo al guardar), para que un
    cambio de web no deje inservible la lista ya registrada.
    """
    archivo = ruta(cliente_id)
    if not archivo.is_file():
        return []
    try:
        lista = json.loads(archivo.read_text(encoding="utf-8") or "[]")
    except ValueError as error:
        raise ErrorEnlaces([f"{archivo.name} no es un JSON válido: {error}"]) from error
    return validar_lista(lista)


def _escribir(cliente_id: str, lista: list[dict]) -> None:
    archivo = ruta(cliente_id)
    lista = sorted(lista, key=lambda e: (e["fecha_alta"], e["dominio"]))
    temporal = archivo.with_suffix(".json.tmp")
    temporal.write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporal.replace(archivo)  # escritura atómica: nunca queda un archivo a medias


def guardar(cliente_id: str, bruto: dict, web_cliente: str = "",
            original: tuple[str, str] | None = None) -> dict:
    """Añade (original=None) o sustituye el enlace con clave 'original'. Impide duplicados."""
    enlace = validar(bruto, web_cliente)
    lista = cargar(cliente_id)
    if original is not None:
        original = (normalizar_dominio(original[0]), _clave_destino(original[1]))
        restantes = [e for e in lista if clave(e) != original]
        if len(restantes) == len(lista):
            raise ErrorEnlaces(["El enlace que intentas editar ya no existe. Recarga la página."])
        lista = restantes
    if any(clave(e) == clave(enlace) for e in lista):
        raise ErrorEnlaces([f"Ya hay un enlace desde {enlace['dominio']} a esa misma página de destino."])
    _escribir(cliente_id, lista + [enlace])
    return enlace


def quitar(cliente_id: str, dominio: str, url_destino: str) -> None:
    lista = cargar(cliente_id)
    objetivo = (normalizar_dominio(dominio), _clave_destino(url_destino))
    restantes = [e for e in lista if clave(e) != objetivo]
    if len(restantes) == len(lista):
        raise ErrorEnlaces(["Ese enlace no existe."])
    _escribir(cliente_id, restantes)
