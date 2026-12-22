"""Copia una vez los datos del cotizador (cotizador_carpinteria) a la base del panel.

Uso (en la carpeta del proyecto, con el .env configurado):
    python -m scripts.importar_cotizador            # MODO PRUEBA: muestra qué copiaría, no escribe
    python -m scripts.importar_cotizador --aplicar  # copia de verdad (haz antes una copia de la BD)

Lee el cotizador con COTIZADOR_DB_* (usuario de solo lectura) y escribe en la base del panel
con DB_*. Se puede repetir: lo que ya existe en el panel no se vuelve a copiar.
"""

import argparse
import sys

from carpinteria import config
from carpinteria.cotizador import db as db_cotizador
from carpinteria.cotizador.importar import importar
from carpinteria.db import nueva_sesion


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aplicar", action="store_true", help="escribe en la base del panel (sin esto, solo prueba)")
    parser.add_argument("--moneda", default="EUR", help="moneda de los precios del cotizador (solo para el informe)")
    args = parser.parse_args(argv)
    if not db_cotizador.configurado():
        print("Falta configurar el cotizador en el .env (COTIZADOR_DB_PASSWORD o COTIZADOR_DB_URL).")
        return 1
    print(f"Origen: {db_cotizador.url_cotizador().render_as_string(hide_password=True)}")
    print(f"Destino (panel): base {config.DB_NAME if not config.DB_URL else 'de DB_URL'}\n")
    with db_cotizador.motor().connect() as origen, nueva_sesion() as db:
        informe = importar(origen, db, aplicar=args.aplicar, moneda=args.moneda)
    print(informe.texto(aplicado=args.aplicar))
    if not args.aplicar:
        print("\nPara copiar de verdad: python -m scripts.importar_cotizador --aplicar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
