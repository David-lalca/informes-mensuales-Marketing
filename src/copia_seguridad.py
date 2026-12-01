"""Copia de seguridad diaria cifrada, fuera del repositorio.

- Destino: COPIA_DESTINO en .env (obligatorio; por ejemplo una carpeta sincronizada en la nube).
- Formato: copia_AAAA-MM-DD.zip, ZIP AES-256 con contraseña. Dentro hay un único archivo
  (contenido.zip) para que no queden a la vista los nombres de clientes ni de archivos.
- Contenido: salida/, clientes/, acciones/, .env y las credenciales de Google (rutas de
  GOOGLE_SERVICE_ACCOUNT_FILE y GOOGLE_OAUTH_CLIENT_FILE) en credenciales/.
- Contraseña: Administrador de credenciales de Windows (servicio COPIA_SERVICIO de .env),
  se define con src/configurar_copia.py. Nunca se escribe en el log.
- Conserva COPIA_DIAS días (30 por defecto). Solo borra archivos con el nombre copia_AAAA-MM-DD.zip.

Restaurar: abrir la copia con 7-Zip o WinRAR y la contraseña; dentro, contenido.zip (sin
contraseña) tiene todo con sus rutas originales.

Uso:
    .venv/Scripts/python.exe src/copia_seguridad.py
"""

import io
import logging
import os
import re
import sys
import tempfile
import zipfile
from datetime import date, timedelta
from pathlib import Path

import keyring
import pyzipper
from dotenv import dotenv_values

RAIZ = Path(__file__).resolve().parents[1]
SERVICIO = dotenv_values(RAIZ / ".env").get("COPIA_SERVICIO") or "informes-copia"
USUARIO = "zip"
NOMBRE = re.compile(r"^copia_(\d{4}-\d{2}-\d{2})\.zip$")
log = logging.getLogger("copia")


def _config() -> tuple[Path, int]:
    from dotenv import dotenv_values

    env = dotenv_values(RAIZ / ".env")
    if not env.get("COPIA_DESTINO"):
        raise RuntimeError("falta COPIA_DESTINO en .env (carpeta donde guardar las copias)")
    destino = Path(env["COPIA_DESTINO"])
    return destino, int(env.get("COPIA_DIAS") or 30)


CARPETAS = ("salida", "clientes", "acciones")


def _contenido() -> tuple[bytes, int]:
    """ZIP interior (sin cifrar, solo en memoria) con las carpetas de datos, .env y credenciales."""
    from dotenv import dotenv_values

    env = dotenv_values(RAIZ / ".env")
    buffer, n = io.BytesIO(), 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for carpeta in CARPETAS:
            for archivo in sorted((RAIZ / carpeta).rglob("*")):
                if archivo.is_file():
                    z.write(archivo, archivo.relative_to(RAIZ).as_posix())
                    n += 1
        z.write(RAIZ / ".env", ".env")
        n += 1
        for clave in ("GOOGLE_SERVICE_ACCOUNT_FILE", "GOOGLE_OAUTH_CLIENT_FILE"):
            ruta = Path(env.get(clave) or "")
            if not ruta.is_file():
                raise RuntimeError(f"no encuentro el archivo de {clave}")
            z.write(ruta, f"credenciales/{ruta.name}")
            n += 1
    return buffer.getvalue(), n


def crear(destino: Path, contrasena: bytes) -> Path:
    if not destino.parent.exists():
        raise RuntimeError(f"no existe {destino.parent} (¿está conectada la unidad o la carpeta sincronizada?)")
    destino.mkdir(exist_ok=True)
    interior, n = _contenido()
    final = destino / f"copia_{date.today().isoformat()}.zip"
    # se escribe primero en local y se mueve al final, para no dejar copias a medias en Drive
    with tempfile.TemporaryDirectory() as tmp:
        temporal = Path(tmp) / final.name
        with pyzipper.AESZipFile(temporal, "w", compression=pyzipper.ZIP_STORED,
                                 encryption=pyzipper.WZ_AES) as z:
            z.setpassword(contrasena)
            z.setencryption(pyzipper.WZ_AES, nbits=256)
            z.writestr("contenido.zip", interior)
        # verificación: se descifra y se comprueba el ZIP interior
        with pyzipper.AESZipFile(temporal) as z:
            z.setpassword(contrasena)
            with zipfile.ZipFile(io.BytesIO(z.read("contenido.zip"))) as interior_zip:
                if interior_zip.testzip() is not None or len(interior_zip.namelist()) != n:
                    raise RuntimeError("la verificación de la copia ha fallado")
        os.replace(temporal, final) if temporal.drive == final.drive else _mover(temporal, final)
    log.info("copia creada: %s (%d archivos, %.1f MB)", final, n, final.stat().st_size / 1e6)
    return final


def _mover(origen: Path, final: Path) -> None:
    parcial = final.with_suffix(".parcial")
    parcial.write_bytes(origen.read_bytes())
    os.replace(parcial, final)


def limpiar(destino: Path, dias: int) -> None:
    limite = date.today() - timedelta(days=dias)
    for archivo in destino.iterdir():
        m = NOMBRE.match(archivo.name)
        if m and date.fromisoformat(m.group(1)) < limite:
            archivo.unlink()
            log.info("copia antigua borrada: %s", archivo.name)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M")
    contrasena = keyring.get_password(SERVICIO, USUARIO)
    if not contrasena:
        log.error("no hay contraseña de copia: ejecuta 'Configurar contraseña copia.bat'")
        return 2
    destino, dias = _config()
    try:
        crear(destino, contrasena.encode("utf-8"))
        limpiar(destino, dias)
    except Exception as error:
        log.error("copia NO realizada: %s: %s", type(error).__name__, error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
