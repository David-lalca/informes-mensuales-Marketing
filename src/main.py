"""Genera los informes mensuales.

Uso:
    python src/main.py --mes anterior                    # todos los clientes activos
    python src/main.py --mes 2026-09 --cliente cliente-demo
    python src/main.py --mes 2026-09 --cliente cliente-demo --nuevo-resumen

Sin --cliente se generan los clientes activos y los inactivos quedan anotados en el log
("omitido: inactivo"). Con --cliente se genera aunque el cliente esté inactivo.
"""

import argparse
import logging
import re
import sys
from datetime import date

from clientes import cargar_cliente, cargar_clientes
from fuentes.comun import mes_anterior
from informe import generar
from seguridad import instalar_registro, ocultar



def resolver_mes(valor: str) -> str:
    if valor == "anterior":
        hoy = date.today()
        return mes_anterior(f"{hoy.year}-{hoy.month:02d}")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", valor):
        raise argparse.ArgumentTypeError("usa AAAA-MM o 'anterior'")
    return valor


def main() -> None:
    parser = argparse.ArgumentParser(description="Informes mensuales de clientes")
    parser.add_argument("--mes", type=resolver_mes, default="anterior", help="AAAA-MM o 'anterior'")
    parser.add_argument("--cliente", help="id del cliente (nombre del .yaml). Sin él, todos los activos")
    parser.add_argument("--nuevo-resumen", action="store_true",
                        help="vuelve a escribir el resumen con Claude aunque ya exista uno revisado")
    args = parser.parse_args()

    instalar_registro()
    if args.cliente:
        clientes = [cargar_cliente(args.cliente)]
    else:
        clientes = []
        for c in cargar_clientes():
            if c.get("activo"):
                clientes.append(c)
                continue
            detalle = ", ".join(x for x in (str(c.get("motivo_inactivo") or "").strip(),
                                            f"desde {c['fecha_estado']}" if c.get("fecha_estado") else "") if x)
            print(f"{c['id']} · {args.mes}: omitido: inactivo" + (f" ({detalle})" if detalle else ""), flush=True)
    if not clientes:
        sys.exit("No hay clientes activos.")

    fallos = 0
    for cliente in clientes:
        print(f"{cliente['id']} · {args.mes} ...", flush=True)
        try:
            destino = generar(cliente, args.mes, regenerar_resumen=args.nuevo_resumen)
            print(f"  OK  {destino}")
        except Exception as error:
            fallos += 1
            logging.exception("  ERROR en %s: %s", cliente["id"], ocultar(error))
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
