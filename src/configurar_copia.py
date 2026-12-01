"""Define la contraseña de las copias de seguridad con una ventana de Windows.

La contraseña se guarda en el Administrador de credenciales de Windows (servicio COPIA_SERVICIO
de .env) y nunca se muestra. Apúntala en un gestor de contraseñas: sin ella no se pueden abrir
las copias. Si la cambias, las copias anteriores siguen necesitando la antigua.
"""

import sys
import tkinter as tk
from tkinter import messagebox, simpledialog

import keyring

from copia_seguridad import SERVICIO, USUARIO

TITULO = "Contraseña de las copias de seguridad"


def main() -> int:
    raiz = tk.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)

    if keyring.get_password(SERVICIO, USUARIO):
        if not messagebox.askyesno(TITULO, "Ya hay una contraseña guardada.\n\n¿Quieres sustituirla?\n"
                                           "(las copias anteriores seguirán necesitando la antigua)",
                                   parent=raiz):
            return 0

    primera = simpledialog.askstring(TITULO, "Contraseña nueva (mínimo 12 caracteres):", show="•", parent=raiz)
    if primera is None:
        return 0
    if len(primera) < 12:
        messagebox.showerror(TITULO, "Demasiado corta: mínimo 12 caracteres.\nNo se ha guardado nada.", parent=raiz)
        return 1
    segunda = simpledialog.askstring(TITULO, "Repítela:", show="•", parent=raiz)
    if segunda != primera:
        messagebox.showerror(TITULO, "No coinciden.\nNo se ha guardado nada.", parent=raiz)
        return 1

    keyring.set_password(SERVICIO, USUARIO, primera)
    messagebox.showinfo(TITULO, "Guardada en el Administrador de credenciales de Windows.\n\n"
                                "Apúntala ahora en tu gestor de contraseñas:\n"
                                "sin ella no se pueden abrir las copias.", parent=raiz)
    return 0


if __name__ == "__main__":
    sys.exit(main())
