# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Crea las cuentas de la aplicación.

Moonrisk no ofrece registro público: las cuentas se crean aquí.

    python crear_usuarios.py                 # cuentas de prueba del equipo
    python crear_usuarios.py ana "Ana Lee" revisor
"""
import getpass
import sys

from moonrisk import crear_app
from moonrisk.modelos import usuario as modelo_usuario

CUENTAS_PRUEBA = [
    ("analista", "Raquel Menjívar", "analista", "Moonrisk.2026.analista"),
    ("revisor", "Diego Salinas", "revisor", "Moonrisk.2026.revisor"),
]


def main():
    app = crear_app()
    with app.app_context():
        if len(sys.argv) >= 4:
            nombre_usuario, nombre, rol = sys.argv[1], sys.argv[2], sys.argv[3]
            if rol not in ("analista", "revisor"):
                sys.exit("El rol debe ser analista o revisor.")
            contrasena = getpass.getpass("Contraseña: ")
            if len(contrasena) < 15:
                sys.exit(
                    "NIST SP 800-63B-4 pide al menos 15 caracteres cuando la contraseña "
                    "es el único factor."
                )
            modelo_usuario.crear(nombre_usuario, nombre, rol, contrasena)
            print(f"Cuenta «{nombre_usuario}» creada con rol {rol}.")
            return

        for nombre_usuario, nombre, rol, contrasena in CUENTAS_PRUEBA:
            if modelo_usuario.por_usuario(nombre_usuario):
                print(f"La cuenta «{nombre_usuario}» ya existe.")
                continue
            modelo_usuario.crear(nombre_usuario, nombre, rol, contrasena)
            print(f"Cuenta de prueba «{nombre_usuario}» ({rol}) · contraseña: {contrasena}")
        print("\nCambie estas contraseñas antes de usar la aplicación fuera del laboratorio.")


if __name__ == "__main__":
    main()
