"""Crea el primer usuario admin del panel (o restablece la contraseña de uno existente).

Uso (en el VPS):
    docker compose -f docker-compose.prod.yml run --rm app \
        python -m scripts.crear_admin --email tu-correo@example.com --nombre "GV"

La contraseña se pide por teclado (no queda en el historial de la terminal).
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from carpinteria.admin.modelos import Usuario
from carpinteria.admin.seguridad import cerrar_sesiones_de, hash_password, validar_password
from carpinteria.db import nueva_sesion


def pedir_password() -> str:
    while True:
        password = getpass.getpass("Contraseña (mínimo 12 caracteres): ")
        error = validar_password(password)
        if error:
            print(error)
            continue
        if password != getpass.getpass("Repite la contraseña: "):
            print("No coinciden, inténtalo de nuevo.")
            continue
        return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--email", required=True)
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--restablecer", action="store_true",
                        help="si el usuario ya existe, cambia su contraseña y lo deja como admin activo")
    args = parser.parse_args(argv)
    email = args.email.strip().lower()

    with nueva_sesion() as db:
        usuario = db.scalar(select(Usuario).where(Usuario.email == email))
        if usuario and not args.restablecer:
            print(f"Ya existe un usuario con el email {email}. Usa --restablecer para cambiar su contraseña.")
            return 1
        password_hash = hash_password(pedir_password())
        if usuario:
            usuario.password_hash, usuario.rol, usuario.activo = password_hash, "admin", True
            cerrar_sesiones_de(db, usuario.id)
        else:
            db.add(Usuario(email=email, nombre=args.nombre.strip(), rol="admin", password_hash=password_hash))
        db.commit()
    print(f"Admin listo: {email}. Entra en /admin/login")
    return 0


if __name__ == "__main__":
    sys.exit(main())
