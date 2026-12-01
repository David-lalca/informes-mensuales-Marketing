"""Oculta secretos en textos y registros.

ocultar(texto) sustituye por [OCULTO] los valores del .env y los patrones típicos de tokens
(Bearer, access_token=, tokens de Meta, OAuth de Google, claves de Anthropic, claves privadas).
instalar_registro() configura logging para que TODO lo que se escribe (mensajes y trazas)
pase por ocultar(), y también las excepciones no capturadas.
"""

import logging
import re
import sys

from dotenv import dotenv_values

from fuentes.comun import RAIZ

MARCA = "[OCULTO]"
PATRONES = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)((?:access_token|refresh_token|client_secret|developer[-_]token|api[-_]?key|appsecret_proof)"
               r"[\"']?\s*[=:]\s*[\"']?)[^\s&\"',}]{6,}"),
    re.compile(r"()EAA[A-Za-z0-9]{20,}"),           # tokens de Meta
    re.compile(r"()ya29\.[A-Za-z0-9._-]{10,}"),     # access token de Google
    re.compile(r"()1//[A-Za-z0-9._-]{20,}"),        # refresh token de Google
    re.compile(r"()sk-ant-[A-Za-z0-9_-]{10,}"),     # clave de Anthropic
    re.compile(r"()-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
]


def _secretos_env() -> list[str]:
    """Valores del .env que parecen secretos (no rutas ni números cortos)."""
    valores = []
    for clave, valor in dotenv_values(RAIZ / ".env").items():
        valor = (valor or "").strip()
        if len(valor) >= 12 and not clave.endswith(("_FILE", "_PATH", "_DIR")):
            valores.append(valor)
    return sorted(valores, key=len, reverse=True)


_SECRETOS = _secretos_env()


def ocultar(texto) -> str:
    texto = str(texto)
    for valor in _SECRETOS:
        texto = texto.replace(valor, MARCA)
    for patron in PATRONES:
        texto = patron.sub(lambda m: m.group(1) + MARCA, texto)
    return texto


class FormatoSeguro(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return ocultar(super().format(record))


def instalar_registro(nivel: int = logging.INFO, formato: str = "%(levelname)s %(message)s") -> None:
    logging.basicConfig(level=nivel, format=formato)
    for manejador in logging.getLogger().handlers:
        manejador.setFormatter(FormatoSeguro(formato))

    def _sin_capturar(tipo, valor, traza):
        import traceback
        sys.stderr.write(ocultar("".join(traceback.format_exception(tipo, valor, traza))))

    sys.excepthook = _sin_capturar
