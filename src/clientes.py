"""Gestión de clientes: un archivo .yaml por cliente en la carpeta clientes/.

Campos vacíos = módulo omitido sin error. "activo" decide si el cliente entra en la generación
mensual; al cambiarlo se anota la fecha en fecha_estado y se puede indicar un motivo.
guardar() conserva cualquier campo que no conozca.

Uso:
    python src/clientes.py listar
    python src/clientes.py añadir <nombre>
    python src/clientes.py quitar <nombre>
    python src/clientes.py activar <nombre>
    python src/clientes.py desactivar <nombre> [--motivo "sin datos"]
    python src/clientes.py logo <nombre> <ruta al logo>
    python src/clientes.py accion <nombre> "texto" [--mes AAAA-MM] [--proximo]
    python src/clientes.py acciones <nombre> [--mes AAAA-MM] [--abrir]
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

import yaml

import acciones

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_CLIENTES = RAIZ / "clientes"
EJEMPLO = "ejemplo"  # clientes/ejemplo.yaml se publica como plantilla y no se carga
FORMATOS_LOGO = (".png", ".jpg", ".jpeg", ".svg", ".webp")

SECCIONES = ["resumen", "search_console", "ga4", "google_ads"]

POR_DEFECTO = {
    "nombre": "",
    "activo": True,
    "motivo_inactivo": "",
    "fecha_estado": "",
    "web": "https://",
    "logo": "",
    "search_console": "",
    "ga4_property_id": "",
    "google_ads_customer_id": "",
    "meta_ads_account_id": "",
    "idioma": "es",
    "tratamiento": "tu",
    "secciones": SECCIONES,
}

# Los valores se escriben en formato JSON, que también es YAML válido
PLANTILLA = """nombre: {nombre}
activo: {activo}  # true = entra en la generación mensual del día 3
motivo_inactivo: {motivo_inactivo}  # por qué está inactivo, p. ej. sin datos o pausado por el cliente
fecha_estado: {fecha_estado}  # fecha del último cambio de "activo" (AAAA-MM-DD), se rellena sola
web: {web}
logo: {logo}  # se asigna desde el panel o con: python src/clientes.py logo <id> <archivo>
search_console: {search_console}  # propiedad exacta, p. ej. sc-domain:example.com o https://www.example.com/
ga4_property_id: {ga4_property_id}  # solo el número
google_ads_customer_id: {google_ads_customer_id}  # vacío si no tiene Google Ads
meta_ads_account_id: {meta_ads_account_id}  # cuenta publicitaria de Meta (act_...), vacío si no tiene
idioma: {idioma}
tratamiento: {tratamiento}  # tu o usted, para el resumen escrito
secciones: {secciones}
"""


def slug(nombre: str) -> str:
    """Convierte 'Bodegas Ñavarro' en 'bodegas-navarro'."""
    texto = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")


def ruta_cliente(nombre: str) -> Path:
    return CARPETA_CLIENTES / f"{slug(nombre)}.yaml"


def cargar_cliente(nombre: str) -> dict:
    ruta = ruta_cliente(nombre)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el cliente '{nombre}' ({ruta.name})")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    datos["id"] = ruta.stem
    return datos


def cargar_clientes(solo_activos: bool = False) -> list[dict]:
    clientes = []
    for ruta in sorted(CARPETA_CLIENTES.glob("*.yaml")):
        if ruta.stem == EJEMPLO:  # plantilla de ejemplo: no es un cliente
            continue
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
        datos["id"] = ruta.stem
        if solo_activos and not datos.get("activo"):
            continue
        clientes.append(datos)
    return clientes


# ---------- Operaciones (las usan la línea de comandos y el panel) ----------

def guardar(cliente_id: str, datos: dict) -> Path:
    """Escribe el .yaml completo del cliente con los comentarios de ayuda.

    los campos que no están en la plantilla se conservan al final (no se borra nada), y si
    cambia "activo" se anota la fecha en fecha_estado."""
    ruta = CARPETA_CLIENTES / f"{cliente_id}.yaml"
    previo = (yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}) if ruta.exists() else {}
    datos = {**previo, **datos}
    datos.pop("id", None)
    if ruta.exists() and bool(previo.get("activo")) != bool(datos.get("activo")):
        datos["fecha_estado"] = date.today().isoformat()
    if datos.get("activo"):
        datos["motivo_inactivo"] = ""
    valores = {**POR_DEFECTO, **{k: v for k, v in datos.items() if k in POR_DEFECTO}}
    texto = PLANTILLA.format(**{k: json.dumps(v, ensure_ascii=False) for k, v in valores.items()})
    extra = {k: v for k, v in datos.items() if k not in POR_DEFECTO}
    if extra:
        lineas = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in extra.items()]
        texto += "# otros campos\n" + "\n".join(lineas) + "\n"
    CARPETA_CLIENTES.mkdir(exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def cambiar_activo(cliente_id: str, activo: bool, motivo: str = "") -> dict:
    """Activa o desactiva sin tocar el resto de la configuración. Devuelve el cliente guardado."""
    cliente = cargar_cliente(cliente_id)
    cambios = {"activo": bool(activo)}
    if not activo:
        cambios["motivo_inactivo"] = (motivo or "").replace("\u2014", ",").strip()[:120]
    guardar(cliente["id"], {**cliente, **cambios})
    return cargar_cliente(cliente["id"])


def crear(nombre: str) -> str:
    nombre = nombre.strip()
    ruta = ruta_cliente(nombre)
    if not slug(nombre):
        raise ValueError("El nombre no es válido")
    if ruta.exists():
        raise FileExistsError(f"Ya existe un cliente con id '{ruta.stem}'")
    guardar(ruta.stem, {"nombre": nombre})
    return ruta.stem


def borrar(cliente_id: str) -> None:
    """Borra el .yaml y el logo. Las acciones y los PDFs se conservan como histórico."""
    ruta = ruta_cliente(cliente_id)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el cliente '{cliente_id}'")
    ruta.unlink()
    for logo_cliente in (CARPETA_CLIENTES / "logos").glob(f"{ruta.stem}.*"):
        logo_cliente.unlink()


def guardar_logo(cliente_id: str, extension: str, contenido: bytes) -> str:
    extension = extension.lower()
    if extension not in FORMATOS_LOGO:
        raise ValueError(f"Formato no admitido. Usa: {', '.join(FORMATOS_LOGO)}")
    cliente = cargar_cliente(cliente_id)
    carpeta = CARPETA_CLIENTES / "logos"
    carpeta.mkdir(exist_ok=True)
    for anterior in carpeta.glob(f"{cliente['id']}.*"):
        anterior.unlink()
    destino = carpeta / f"{cliente['id']}{extension}"
    destino.write_bytes(contenido)
    relativa = destino.relative_to(RAIZ).as_posix()
    guardar(cliente["id"], {**cliente, "logo": relativa})
    return relativa


# ---------- Línea de comandos ----------

def listar(_args) -> None:
    clientes = cargar_clientes()
    if not clientes:
        print("No hay clientes. Añade uno con: python src/clientes.py añadir <nombre>")
        return
    print(f"{'ID':<20} {'NOMBRE':<25} {'ESTADO':<10} MÓDULOS")
    for c in clientes:
        modulos = [
            etiqueta
            for campo, etiqueta in (
                ("search_console", "SC"),
                ("ga4_property_id", "GA4"),
                ("google_ads_customer_id", "Ads"),
                ("meta_ads_account_id", "Meta"),
            )
            if str(c.get(campo) or "").strip()
        ]
        estado = "activo" if c.get("activo") else "inactivo"
        print(f"{c['id']:<20} {c.get('nombre', ''):<25} {estado:<10} {', '.join(modulos) or 'sin configurar'}")


def anadir(args) -> None:
    try:
        cliente_id = crear(args.nombre)
    except (FileExistsError, ValueError) as error:
        sys.exit(str(error))
    print(f"Creado: clientes/{cliente_id}.yaml. Rellena las propiedades en ese archivo o desde el panel.")


def quitar(args) -> None:
    ruta = ruta_cliente(args.nombre)
    if not ruta.exists():
        sys.exit(f"No existe el cliente '{args.nombre}'")
    if not args.si:
        respuesta = input(f"¿Borrar clientes/{ruta.name}? Escribe 'si' para confirmar: ")
        if respuesta.strip().lower() not in ("si", "sí"):
            print("Cancelado.")
            return
    borrar(ruta.stem)
    print(f"Eliminado: clientes/{ruta.name}")


def cambiar_estado(args, activo: bool) -> None:
    try:
        cliente = cargar_cliente(args.nombre)
    except FileNotFoundError as error:
        sys.exit(str(error))
    cambiar_activo(cliente["id"], activo, getattr(args, "motivo", ""))
    print(f"{cliente['id']}: {'activado' if activo else 'desactivado'}")


def logo(args) -> None:
    origen = Path(args.archivo).expanduser()
    if not origen.is_file():
        sys.exit(f"No encuentro el archivo: {origen}")
    try:
        relativa = guardar_logo(slug(args.nombre), origen.suffix, origen.read_bytes())
    except (FileNotFoundError, ValueError) as error:
        sys.exit(str(error))
    print(f"Logo de {slug(args.nombre)} guardado en {relativa}")


def _mes_actual() -> str:
    hoy = date.today()
    return f"{hoy.year}-{hoy.month:02d}"


def accion(args) -> None:
    cliente = cargar_cliente(args.nombre)
    archivo = acciones.anadir(cliente, args.mes, args.texto, proximo=args.proximo)
    apartado = "próximos pasos" if args.proximo else "realizadas"
    print(f"Añadida a {apartado} de {cliente['id']} ({args.mes}): {archivo.relative_to(RAIZ).as_posix()}")


def ver_acciones(args) -> None:
    cliente = cargar_cliente(args.nombre)
    if args.abrir:
        archivo = acciones.crear_si_falta(cliente, args.mes)
        os.startfile(archivo)  # abre el Bloc de notas (o el editor asociado a .txt)
        print(f"Abierto: {archivo.relative_to(RAIZ).as_posix()}")
        return
    datos = acciones.cargar(cliente["id"], args.mes)
    print(f"{cliente['nombre']} · {args.mes}")
    for titulo, clave in (("Realizadas", "realizadas"), ("Próximos pasos", "proximos")):
        print(f"\n{titulo}:")
        for i, texto in enumerate(datos[clave], 1):
            print(f"  {i}. {texto}")
        if not datos[clave]:
            print("  (ninguna)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gestión de clientes de los informes mensuales")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("listar").set_defaults(func=listar)

    p = sub.add_parser("añadir", aliases=["anadir"])
    p.add_argument("nombre")
    p.set_defaults(func=anadir)

    p = sub.add_parser("quitar")
    p.add_argument("nombre")
    p.add_argument("--si", action="store_true", help="no pedir confirmación")
    p.set_defaults(func=quitar)

    p = sub.add_parser("activar")
    p.add_argument("nombre")
    p.set_defaults(func=lambda a: cambiar_estado(a, True))

    p = sub.add_parser("desactivar")
    p.add_argument("nombre")
    p.add_argument("--motivo", default="", help='p. ej. "sin datos" o "pausado por el cliente"')
    p.set_defaults(func=lambda a: cambiar_estado(a, False))

    p = sub.add_parser("logo", help="asigna el logo del cliente (png, jpg, svg o webp)")
    p.add_argument("nombre")
    p.add_argument("archivo")
    p.set_defaults(func=logo)

    p = sub.add_parser("accion", help="añade una acción realizada (o un próximo paso con --proximo)")
    p.add_argument("nombre")
    p.add_argument("texto")
    p.add_argument("--mes", default=_mes_actual(), help="AAAA-MM. Por defecto, el mes en curso")
    p.add_argument("--proximo", action="store_true", help="guardar como próximo paso")
    p.set_defaults(func=accion)

    p = sub.add_parser("acciones", help="muestra las acciones del mes (--abrir para editarlas)")
    p.add_argument("nombre")
    p.add_argument("--mes", default=_mes_actual(), help="AAAA-MM. Por defecto, el mes en curso")
    p.add_argument("--abrir", action="store_true", help="abre el archivo en el Bloc de notas")
    p.set_defaults(func=ver_acciones)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
