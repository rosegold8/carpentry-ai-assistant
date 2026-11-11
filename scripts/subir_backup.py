"""Sube una copia de la BD a Google Drive (carpeta "Copias BD") y borra las antiguas.

Lo llama scripts/backup_bd.sh cada noche:
    docker compose -f docker-compose.prod.yml run --rm -v "$PWD/backups:/backups:ro" app \
        python -m scripts.subir_backup /backups/bd-2026-11-10.sql.gz

Las copias de más de DRIVE_BACKUP_DIAS días (30 por defecto) se envían a la papelera
de Drive (recuperables otros 30 días); nunca se borran definitivamente.
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from carpinteria import config
from carpinteria.admin import drive

PREFIJO = "bd-"
MIME_GZIP = "application/gzip"


def subir_copia(ruta: Path) -> dict:
    destino = drive.carpeta(drive.CARPETA_COPIAS)
    with ruta.open("rb") as archivo:
        return drive.subir(archivo, ruta.name, MIME_GZIP, destino)


def limpiar_antiguas(dias: int, ahora: datetime | None = None) -> list[str]:
    """Envía a la papelera las copias bd-*.sql.gz con más de `dias` días. Devuelve sus nombres."""
    limite = (ahora or datetime.now(timezone.utc)) - timedelta(days=dias)
    retiradas = []
    for archivo in drive.listar(drive.carpeta(drive.CARPETA_COPIAS)):
        creado = datetime.fromisoformat(archivo["createdTime"].replace("Z", "+00:00"))
        if archivo["name"].startswith(PREFIJO) and creado < limite:
            drive.a_papelera(archivo["id"])
            retiradas.append(archivo["name"])
    return retiradas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sube una copia de la BD a Google Drive")
    parser.add_argument("archivo", type=Path, help="ruta al .sql.gz generado por mariadb-dump")
    parser.add_argument("--dias", type=int, default=config.DRIVE_BACKUP_DIAS,
                        help="días que se conservan las copias en Drive (0 = no borrar)")
    args = parser.parse_args(argv)

    ruta: Path = args.archivo
    if not ruta.is_file():
        print(f"No existe {ruta}", file=sys.stderr)
        return 1
    if ruta.stat().st_size < 100:
        print(f"{ruta} está casi vacío: la copia parece fallida, no se sube.", file=sys.stderr)
        return 1

    subido = subir_copia(ruta)
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · subida {subido['name']} "
          f"({int(subido.get('size') or 0) // 1024} KB) a Drive/{drive.CARPETA_COPIAS}")
    if args.dias > 0:
        for nombre in limpiar_antiguas(args.dias):
            print(f"Enviada a la papelera (más de {args.dias} días): {nombre}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
