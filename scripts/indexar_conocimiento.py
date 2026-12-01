"""Reindexa la base de conocimiento del asistente (data/knowledge) en la base de datos.

Uso (en el VPS, tras desplegar o al cambiar documentos a mano):
    docker compose -f docker-compose.prod.yml run --rm app python -m scripts.indexar_conocimiento

Hace lo mismo que el botón "Reindexar" de /admin/conocimiento: solo reprocesa los
archivos que cambiaron y borra del índice los que ya no existen.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # permite ejecutarlo fuera de Docker

from carpinteria.db import nueva_sesion  # noqa: E402
from carpinteria.rag.ingesta import carpeta_conocimiento, reindexar  # noqa: E402


def main() -> int:
    with nueva_sesion() as db:
        resumen = reindexar(db)
    print(f"Carpeta: {carpeta_conocimiento()}")
    print(f"Nuevos: {len(resumen.nuevos)} · actualizados: {len(resumen.actualizados)} · "
          f"sin cambios: {len(resumen.sin_cambios)} · eliminados: {len(resumen.eliminados)} · "
          f"vectores calculados: {resumen.vectores_calculados}")
    for nombre, error in resumen.errores.items():
        print(f"ERROR en {nombre}: {error}")
    return 1 if resumen.errores else 0


if __name__ == "__main__":
    sys.exit(main())
