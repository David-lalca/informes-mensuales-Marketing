"""Utilidades compartidas por los módulos de datos."""

import calendar
import os
from datetime import date
from pathlib import Path

import truststore
from dotenv import load_dotenv
from google.oauth2 import service_account

# Usa el almacén de certificados del sistema (necesario si un antivirus o proxy intercepta HTTPS)
truststore.inject_into_ssl()

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")


def preparar_grpc() -> None:
    """gRPC (Google Ads) no usa truststore: se le pasan las raíces de Windows en un PEM."""
    import ssl

    pem = RAIZ / ".cache" / "raices_windows.pem"
    if not pem.exists():
        pem.parent.mkdir(exist_ok=True)
        certs = {
            ssl.DER_cert_to_PEM_cert(der)
            for almacen in ("ROOT", "CA")
            for der, codificacion, _ in ssl.enum_certificates(almacen)
            if codificacion == "x509_asn"
        }
        pem.write_text("".join(certs), encoding="ascii")
    os.environ.setdefault("GRPC_DEFAULT_SSL_ROOTS_FILE_PATH", str(pem))


def credenciales_servicio(scopes: list[str]):
    return service_account.Credentials.from_service_account_file(
        os.environ["GOOGLE_SERVICE_ACCOUNT_FILE"], scopes=scopes
    )


def rango_mes(mes: str) -> tuple[str, str]:
    """'2026-09' -> ('2026-09-01', '2026-09-30')."""
    anio, m = map(int, mes.split("-"))
    ultimo = calendar.monthrange(anio, m)[1]
    return date(anio, m, 1).isoformat(), date(anio, m, ultimo).isoformat()


def mes_anterior(mes: str) -> str:
    anio, m = map(int, mes.split("-"))
    return f"{anio - 1}-12" if m == 1 else f"{anio}-{m - 1:02d}"


def variacion(actual: float, anterior: float) -> float | None:
    """Variación porcentual. None si no hay base de comparación."""
    if not anterior:
        return None
    return round((actual - anterior) / anterior * 100, 1)


def comparar(actual: dict, anterior: dict) -> dict:
    return {
        "actual": actual,
        "anterior": anterior,
        "variacion": {k: variacion(actual[k], anterior.get(k, 0)) for k in actual},
    }
