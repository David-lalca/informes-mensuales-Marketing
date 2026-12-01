"""Genera ejemplos/informe_ejemplo.pdf con datos TOTALMENTE INVENTADOS (no llama a ninguna API).

Usa la marca neutra de config/marca.ejemplo.json y la marca de agua "EJEMPLO".
Los datos salen de una semilla fija, así que el PDF es siempre el mismo.

Uso:
    .venv/Scripts/python.exe ejemplos/generar_ejemplo.py
"""

import calendar
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import marca  # noqa: E402

marca.ARCHIVO = RAIZ / "config" / "no-existe.json"  # fuerza la marca neutra del ejemplo
marca.cargar()["marca_agua"] = "EJEMPLO"

import informe  # noqa: E402
from fuentes.comun import comparar  # noqa: E402

MES, MES_ANTERIOR = "2026-10", "2026-09"
azar = random.Random(2026)


def dias(mes: str) -> list[str]:
    anio, m = map(int, mes.split("-"))
    return [f"{mes}-{d:02d}" for d in range(1, calendar.monthrange(anio, m)[1] + 1)]


def serie(mes: str, base: float, ruido: float = 0.25) -> list[int]:
    return [max(0, round(base * (1 + azar.uniform(-ruido, ruido)) * (0.8 if i % 7 in (5, 6) else 1)))
            for i, _ in enumerate(dias(mes))]


def search_console() -> dict:
    def mes(m: str, base: float) -> tuple[dict, list]:
        clics = serie(m, base)
        impresiones = [round(c * azar.uniform(9, 13)) for c in clics]
        evol = [{"fecha": f, "clics": c, "impresiones": i, "ctr": round(c / i * 100, 2) if i else 0.0,
                 "posicion": round(azar.uniform(6, 11), 1)} for f, c, i in zip(dias(m), clics, impresiones)]
        tot = {"clics": sum(clics), "impresiones": sum(impresiones)}
        tot["ctr"] = round(tot["clics"] / tot["impresiones"] * 100, 2)
        tot["posicion"] = round(sum(e["posicion"] for e in evol) / len(evol), 1)
        return tot, evol

    actual, evol = mes(MES, 64)
    anterior, evol_ant = mes(MES_ANTERIOR, 55)
    consultas = ["cliente demo", "cliente demo opiniones", "tienda ejemplo online", "regalos originales",
                 "envío gratis ejemplo", "cliente demo horario", "productos artesanos", "ofertas otoño",
                 "cliente demo teléfono", "comprar online ejemplo"]
    paginas = ["/", "/productos/", "/ofertas/", "/contacto/", "/blog/guia-de-regalos/", "/sobre-nosotros/",
               "/productos/novedades/", "/envios/", "/blog/ideas-de-otono/", "/preguntas-frecuentes/"]

    def top(nombres, clave):
        valores = sorted((round(actual["clics"] * azar.uniform(0.02, 0.2)) for _ in nombres), reverse=True)
        return [{clave: n, "clics": v, "impresiones": v * azar.randint(8, 20), "ctr": round(azar.uniform(3, 15), 2),
                 "posicion": round(azar.uniform(1.5, 12), 1)} for n, v in zip(nombres, valores)]

    return {"propiedad": "sc-domain:example.com", "totales": comparar(actual, anterior),
            "evolucion": evol, "evolucion_anterior": evol_ant,
            "top_consultas": top(consultas, "consulta"), "top_paginas": top(paginas, "pagina")}


def ga4() -> dict:
    def mes(m: str, base: float) -> tuple[dict, list]:
        sesiones = serie(m, base)
        usuarios = [round(s * azar.uniform(0.7, 0.85)) for s in sesiones]
        tot = {"usuarios": round(sum(usuarios) * 0.8), "sesiones": sum(sesiones)}
        tot["usuarios_nuevos"] = round(tot["usuarios"] * 0.72)
        tot["sesiones_interaccion"] = round(tot["sesiones"] * 0.64)
        tot["tasa_interaccion"] = round(tot["sesiones_interaccion"] / tot["sesiones"] * 100, 1)
        tot["conversiones"] = round(tot["sesiones"] * 0.031)
        return tot, [{"fecha": f, "sesiones": s, "usuarios": u} for f, s, u in zip(dias(m), sesiones, usuarios)]

    actual, evol = mes(MES, 150)
    anterior, evol_ant = mes(MES_ANTERIOR, 132)
    reparto = [("Organic Search", 0.46), ("Direct", 0.2), ("Paid Search", 0.12), ("Organic Social", 0.09),
               ("Paid Social", 0.07), ("Referral", 0.04), ("Email", 0.02)]
    canales = [{"canal": c, "sesiones": round(actual["sesiones"] * p), "usuarios": round(actual["usuarios"] * p),
                "conversiones": round(actual["conversiones"] * p)} for c, p in reparto]
    paginas = ["/", "/productos/", "/ofertas/", "/blog/guia-de-regalos/", "/contacto/",
               "/productos/novedades/", "/envios/", "/sobre-nosotros/", "/blog/ideas-de-otono/", "/carrito/"]
    vistas = sorted((azar.randint(180, 2400) for _ in paginas), reverse=True)
    return {"propiedad": "000000000", "totales": comparar(actual, anterior), "canales": canales,
            "top_paginas": [{"pagina": p, "vistas": v, "usuarios": round(v * 0.6)} for p, v in zip(paginas, vistas)],
            "dispositivos": [{"dispositivo": d, "sesiones": round(actual["sesiones"] * p)}
                             for d, p in (("mobile", 0.68), ("desktop", 0.28), ("tablet", 0.04))],
            "evolucion": evol, "evolucion_anterior": evol_ant}


def google_ads() -> dict:
    def fila(gasto, impresiones, clics, conversiones):
        return {"gasto": round(gasto, 2), "impresiones": impresiones, "clics": clics,
                "ctr": round(clics / impresiones * 100, 2) if impresiones else 0.0,
                "cpc": round(gasto / clics, 2) if clics else 0.0, "conversiones": conversiones,
                "coste_conversion": round(gasto / conversiones, 2) if conversiones else 0.0}

    def mes(m: str, base: float) -> tuple[dict, list]:
        evol = []
        for f in dias(m):
            gasto = base * azar.uniform(0.75, 1.25)
            clics = round(gasto / azar.uniform(0.45, 0.7))
            evol.append({"fecha": f, **fila(gasto, round(clics * azar.uniform(12, 18)), clics, azar.choice([0, 0, 1, 1, 2]))})
        tot = fila(sum(e["gasto"] for e in evol), sum(e["impresiones"] for e in evol),
                   sum(e["clics"] for e in evol), sum(e["conversiones"] for e in evol))
        return tot, evol

    actual, evol = mes(MES, 9.5)
    anterior, evol_ant = mes(MES_ANTERIOR, 8.8)
    campanas = []
    for nombre, parte in (("Búsqueda | Marca", 0.35), ("Búsqueda | Productos", 0.65)):
        c = fila(actual["gasto"] * parte, round(actual["impresiones"] * parte), round(actual["clics"] * parte),
                 round(actual["conversiones"] * parte))
        campanas.append({"campana": nombre, "estado": "ENABLED", **c})
    return {"cuenta": "0000000000", "totales": comparar(actual, anterior), "campanas": campanas,
            "evolucion": evol, "evolucion_anterior": evol_ant}


def meta_ads() -> dict:
    campanas = [("[01/10/26] Cliente Demo | Campaña de otoño", 0.6), ("[15/10/26] Cliente Demo | Visitas a la web", 0.4)]
    lista_dias = []
    for f in dias(MES):
        gasto = round(azar.uniform(1.4, 2.6), 2)
        impresiones = round(gasto * azar.uniform(650, 800))
        clics = round(impresiones * azar.uniform(0.05, 0.08))
        lista_dias.append({"fecha": f, "gasto": gasto, "alcance": round(impresiones * 0.88),
                           "impresiones": impresiones, "clics_enlace": clics, "resultados": round(clics * 0.8)})
    tot = {k: sum(d[k] for d in lista_dias) for k in ("gasto", "impresiones", "clics_enlace", "resultados")}
    tot["gasto"] = round(tot["gasto"], 2)
    tot["alcance"] = round(tot["impresiones"] * 0.62)
    return {
        "fuente": "Datos inventados para el ejemplo",
        "cuenta_meta_ads": "act_0000000000",
        "fecha_extraccion": "2026-11-03T09:00:00+01:00",
        "periodo": {"desde": f"{MES}-01", "hasta": dias(MES)[-1]},
        "totales": tot,
        "campanas": [{"id": str(i), "nombre": n, "objetivo": "OUTCOME_TRAFFIC", "gasto": round(tot["gasto"] * p, 2),
                      "alcance": round(tot["alcance"] * p * 1.1), "impresiones": round(tot["impresiones"] * p),
                      "clics_enlace": round(tot["clics_enlace"] * p), "resultados": round(tot["resultados"] * p),
                      "tipo_resultado": "Omni landing page view"} for i, (n, p) in enumerate(campanas, 1)],
        "dias": lista_dias,
    }


def enlaces() -> dict:
    def periodo(sesiones):
        return {"sesiones": sesiones, "usuarios": round(sesiones * 0.85), "sesiones_interaccion": round(sesiones * 0.6),
                "eventos_clave": round(sesiones * 0.05), "duracion_media": azar.uniform(40, 160)}

    lista = [("blog.example.org", "https://www.example.com/productos/", "2026-06-01", 60.0, 34, 152),
             ("revista.example.net", "https://www.example.com/", "2026-09-10", 45.0, 18, 29),
             ("directorio.example.org", "https://www.example.com/", "2026-03-01", 0.0, 3, 21)]
    return {"propiedad": "000000000", "mes": MES, "hasta": dias(MES)[-1],
            "enlaces": [{"dominio": d, "url_origen": "", "url_destino": u, "fecha_alta": a, "coste": c, "notas": "",
                         "mes": periodo(m), "acumulado": periodo(t)} for d, u, a, c, m, t in lista]}


def main() -> None:
    cliente = {"id": "cliente-demo", "nombre": "Cliente Demo", "web": "https://www.example.com/", "idioma": "es",
               "secciones": ["resumen", "search_console", "ga4", "google_ads"]}
    datos = {"search_console": search_console(), "ga4": ga4(), "google_ads": google_ads(),
             "meta_ads": meta_ads(), "enlaces": enlaces()}
    textos = {"resumen": "Octubre ha sido un buen mes para Cliente Demo: más visitas desde Google y más personas "
                         "en la web que en septiembre. Los anuncios de otoño han traído tráfico a buen precio. "
                         "(Texto de ejemplo, todos los datos de este informe son inventados.)"}
    acciones_mes = {"realizadas": ["Revisión de los títulos de las páginas de productos",
                                   "Nueva campaña de otoño en Facebook e Instagram",
                                   "Artículo en el blog: guía de regalos"],
                    "proximos": ["Preparar la campaña de Navidad", "Mejorar la velocidad de la página de inicio"]}
    html = informe.render_html(cliente, MES, datos, textos, acciones_mes)
    destino = RAIZ / "ejemplos" / "informe_ejemplo.pdf"
    informe.html_a_pdf(html, destino)
    print(f"Generado: {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
