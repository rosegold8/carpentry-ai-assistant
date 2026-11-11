#!/bin/bash
# Crea los usuarios de MariaDB con permisos mínimos. MariaDB lo ejecuta UNA sola vez,
# al crear el volumen de datos (docker-entrypoint-initdb.d).
#
# Es un .sh y no un .sql porque tiene que leer las contraseñas de los secretos de
# Docker (/run/secrets/...): un .sql no puede leer archivos ni variables de entorno.
set -euo pipefail

APP=$(cat "$DB_APP_PASSWORD_FILE")
MIGRA=$(cat "$DB_MIGRA_PASSWORD_FILE")
BACKUP=$(cat "$DB_BACKUP_PASSWORD_FILE")
HEIDI=$(cat "$DB_HEIDI_PASSWORD_FILE")
RED="${DB_RED_DOCKER:-172.30.0.%}"     # subred "backend" de docker-compose.prod.yml
TUNEL="${DB_IP_TUNEL:-172.30.0.1}"     # puerta de enlace de esa red (llegada del túnel SSH)

mariadb --protocol=socket -uroot -p"$(cat "$MARIADB_ROOT_PASSWORD_FILE")" <<SQL
CREATE USER 'carp_app'@'${RED}' IDENTIFIED BY '${APP}';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`Database_Carpentry\`.* TO 'carp_app'@'${RED}';

CREATE USER 'carp_migra'@'${RED}' IDENTIFIED BY '${MIGRA}';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON \`Database_Carpentry\`.* TO 'carp_migra'@'${RED}';

CREATE USER 'carp_backup'@'localhost' IDENTIFIED BY '${BACKUP}';
GRANT SELECT, LOCK TABLES, SHOW VIEW, TRIGGER, EVENT ON \`Database_Carpentry\`.* TO 'carp_backup'@'localhost';

CREATE USER 'carp_heidi'@'${TUNEL}' IDENTIFIED BY '${HEIDI}';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`Database_Carpentry\`.* TO 'carp_heidi'@'${TUNEL}';
FLUSH PRIVILEGES;
SQL

echo "Usuarios de la base de datos creados: carp_app, carp_migra, carp_backup, carp_heidi"
