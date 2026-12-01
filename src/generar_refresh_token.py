"""Genera el refresh token de Google Ads con el cliente OAuth de escritorio y lo guarda en .env.

Uso (una sola vez, o si el token caduca o se revoca):
    .venv/Scripts/python.exe src/generar_refresh_token.py --mcc 123-456-7890

Se abre el navegador: entra con la cuenta que tiene acceso a tu cuenta de administrador (MCC)
y acepta. Recomendado: que esa cuenta tenga acceso de solo lectura.
- El token se escribe en .env (GOOGLE_ADS_REFRESH_TOKEN) y nunca se muestra.
- Con --mcc también se guarda GOOGLE_ADS_LOGIN_CUSTOMER_ID.
- Al final comprueba el acceso con una llamada de solo lectura (cuentas accesibles).
"""

import argparse
import json
import os
import sys

import truststore

truststore.inject_into_ssl()

from dotenv import load_dotenv, set_key  # noqa: E402
from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402

from fuentes.comun import RAIZ, preparar_grpc  # noqa: E402

SCOPES = ["https://www.googleapis.com/auth/adwords"]
ENV = RAIZ / ".env"


def _cliente_oauth() -> tuple[str, dict]:
    ruta = os.environ.get("GOOGLE_OAUTH_CLIENT_FILE", "")
    if not ruta or not os.path.exists(ruta):
        sys.exit("Falta GOOGLE_OAUTH_CLIENT_FILE en .env o el archivo no existe.")
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    if "installed" not in datos:
        sys.exit("El cliente OAuth no es de tipo 'Escritorio' (falta la clave 'installed').")
    return ruta, datos["installed"]


def _comprobar(oauth: dict, refresh_token: str) -> None:
    """Llamada de solo lectura: lista las cuentas a las que da acceso el token."""
    from google.ads.googleads.client import GoogleAdsClient

    preparar_grpc()
    ads = GoogleAdsClient.load_from_dict({
        "developer_token": os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"],
        "refresh_token": refresh_token,
        "client_id": oauth["client_id"],
        "client_secret": oauth["client_secret"],
        "use_proto_plus": True,
    })
    cuentas = ads.get_service("CustomerService").list_accessible_customers().resource_names
    ids = [c.split("/")[-1] for c in cuentas]
    mcc = os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", "").replace("-", "")
    print(f"Comprobación OK: el token da acceso directo a {len(ids)} cuenta(s).")
    if mcc:
        print(f"MCC configurada {'incluida' if mcc in ids else 'NO incluida'} entre las cuentas accesibles.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mcc", help="id de la MCC (con o sin guiones) para GOOGLE_ADS_LOGIN_CUSTOMER_ID")
    parser.add_argument("--sin-comprobar", action="store_true", help="no hacer la llamada de comprobación")
    args = parser.parse_args()

    load_dotenv(ENV, override=True)
    ruta, oauth = _cliente_oauth()

    flow = InstalledAppFlow.from_client_secrets_file(ruta, scopes=SCOPES)
    print("Se abre el navegador. Inicia sesión con la cuenta que gestiona la MCC y acepta los permisos.", flush=True)
    cred = flow.run_local_server(port=0, prompt="consent", access_type="offline", open_browser=True,
                                 success_message="Listo. Ya puedes cerrar esta pestaña.")
    if not cred.refresh_token:
        sys.exit("Google no ha devuelto refresh token. Revoca el acceso de la app en tu cuenta de Google y repite.")

    set_key(str(ENV), "GOOGLE_ADS_REFRESH_TOKEN", cred.refresh_token, quote_mode="never")
    os.environ["GOOGLE_ADS_REFRESH_TOKEN"] = cred.refresh_token
    print("Refresh token guardado en .env (no se muestra).")

    if args.mcc:
        mcc = args.mcc.replace("-", "").strip()
        if not mcc.isdigit() or len(mcc) != 10:
            sys.exit("--mcc debe tener 10 dígitos.")
        set_key(str(ENV), "GOOGLE_ADS_LOGIN_CUSTOMER_ID", mcc, quote_mode="never")
        os.environ["GOOGLE_ADS_LOGIN_CUSTOMER_ID"] = mcc
        print("MCC guardada en .env.")

    if not args.sin_comprobar:
        try:
            _comprobar(oauth, cred.refresh_token)
        except Exception as error:  # el token ya está guardado; solo se informa
            print(f"Aviso: la comprobación ha fallado ({type(error).__name__}). Revisa developer token y permisos.")


if __name__ == "__main__":
    main()
