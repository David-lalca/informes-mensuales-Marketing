"""Acciones realizadas y próximos pasos por cliente y mes.

Se guardan en acciones/<cliente>/<AAAA-MM>.txt, un archivo de texto que se puede editar
con el Bloc de notas: una acción por línea, bajo su apartado.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "acciones"

REALIZADAS = "## Realizadas"
PROXIMOS = "## Próximos pasos"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

PLANTILLA = """# Acciones para {nombre} · {mes_txt}
# Escribe una acción por línea debajo de cada apartado. Frases cortas y claras.
# Las líneas que empiezan por un solo # no salen en el informe.

{realizadas}

{proximos}
"""


def ruta(cliente_id: str, mes: str) -> Path:
    return CARPETA / cliente_id / f"{mes}.txt"


def crear_si_falta(cliente: dict, mes: str) -> Path:
    archivo = ruta(cliente["id"], mes)
    if not archivo.exists():
        archivo.parent.mkdir(parents=True, exist_ok=True)
        anio, m = mes.split("-")
        archivo.write_text(
            PLANTILLA.format(nombre=cliente.get("nombre", cliente["id"]),
                             mes_txt=f"{MESES[int(m) - 1]} {anio}",
                             realizadas=REALIZADAS, proximos=PROXIMOS),
            encoding="utf-8",
        )
    return archivo


def cargar(cliente_id: str, mes: str) -> dict:
    """Devuelve {'realizadas': [...], 'proximos': [...]}. Vacío si no hay archivo."""
    resultado = {"realizadas": [], "proximos": []}
    archivo = ruta(cliente_id, mes)
    if not archivo.exists():
        return resultado
    apartado = "realizadas"
    for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
        texto = linea.strip()
        if texto.lower().startswith("## pr"):
            apartado = "proximos"
        elif texto.lower().startswith("## "):
            apartado = "realizadas"
        elif texto and not texto.startswith("#"):
            resultado[apartado].append(texto.lstrip("-•* ").strip())
    return resultado


def guardar(cliente: dict, mes: str, realizadas: list[str], proximos: list[str]) -> Path:
    """Reescribe el archivo del mes con las dos listas (lo usa el panel)."""
    archivo = ruta(cliente["id"], mes)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    anio, m = mes.split("-")
    limpiar = lambda lineas: [l.strip() for l in lineas if l.strip() and not l.strip().startswith("#")]
    texto = PLANTILLA.format(
        nombre=cliente.get("nombre", cliente["id"]), mes_txt=f"{MESES[int(m) - 1]} {anio}",
        realizadas="\n".join([REALIZADAS, *limpiar(realizadas)]),
        proximos="\n".join([PROXIMOS, *limpiar(proximos)]),
    )
    archivo.write_text(texto, encoding="utf-8")
    return archivo


def anadir(cliente: dict, mes: str, texto: str, proximo: bool = False) -> Path:
    """Añade una línea al final del apartado correspondiente."""
    archivo = crear_si_falta(cliente, mes)
    lineas = archivo.read_text(encoding="utf-8-sig").splitlines()
    cabecera = PROXIMOS if proximo else REALIZADAS
    try:
        inicio = next(i for i, l in enumerate(lineas) if l.strip().lower() == cabecera.lower())
    except StopIteration:
        lineas += ["", cabecera]
        inicio = len(lineas) - 1
    fin = next((i for i in range(inicio + 1, len(lineas)) if lineas[i].strip().startswith("## ")), len(lineas))
    while fin - 1 > inicio and not lineas[fin - 1].strip():
        fin -= 1
    lineas.insert(fin, texto.strip())
    archivo.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return archivo
