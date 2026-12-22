#!/bin/bash
# Copia diaria de la BD: 14 días en el VPS y una copia fuera del servidor (Drive/Copias BD).
# Se instala en /opt/carpinteria/backup_bd.sh (lo copia el despliegue) y se programa con cron:
#   15 3 * * * /opt/carpinteria/backup_bd.sh >> /opt/carpinteria/backups/backup.log 2>&1
set -euo pipefail
cd /opt/carpinteria
C="docker compose -f docker-compose.prod.yml"
F=backups/bd-$(date +%F).sql.gz

$C exec -T db sh -c \
  'mariadb-dump -ucarp_backup -p"$(cat /run/secrets/db_backup_password)" --single-transaction --routines --triggers --events Database_Carpentry' \
  | gzip > "$F"
find backups -name 'bd-*.sql.gz' -mtime +14 -delete      # antes de subir: se limpia aunque Drive falle

$C run --rm --no-deps -v "$PWD/backups:/backups:ro" app python -m scripts.subir_backup "/$F"
