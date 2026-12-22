#!/bin/bash
# Prepara un VPS Ubuntu 24.04 vacío para DecoJerry. Se ejecuta UNA vez, como root:
#   curl -fsSL https://raw.githubusercontent.com/rosegold8/carpentry-ai-assistant/main/scripts/preparar_vps.sh -o preparar.sh
#   sudo bash preparar.sh midominio.com
# Se puede repetir: no cambia las contraseñas, el .env ni la clave de despliegue ya creados.
# Al final muestra los tres secretos que hay que pegar en GitHub (entorno production).
set -euo pipefail

DOMINIO="${1:-}"
REPO=https://raw.githubusercontent.com/rosegold8/carpentry-ai-assistant/main
ROLLOUT=https://raw.githubusercontent.com/wowu/docker-rollout/v0.14/docker-rollout
DIR=/opt/carpinteria

[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo."; exit 1; }
[[ "$DOMINIO" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || {
  echo "Uso: sudo bash $0 midominio.com   (en minúsculas, sin https:// ni www)"; exit 1; }

echo "==> Programas y actualizaciones de seguridad"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq ca-certificates curl openssl cron ufw fail2ban unattended-upgrades
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL "$ROLLOUT" -o /usr/local/lib/docker/cli-plugins/docker-rollout
chmod 755 /usr/local/lib/docker/cli-plugins/docker-rollout
systemctl enable --now docker fail2ban cron

echo "==> Cortafuegos: solo SSH y web"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

if [[ -z "$(swapon --show)" && ! -e /swapfile ]]; then
  echo "==> Memoria de intercambio (2 GB)"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> Usuario deploy (entra solo con clave) y SSH"
id deploy >/dev/null 2>&1 || useradd --create-home --shell /bin/bash deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
CLAVE=/root/github_deploy
[[ -f $CLAVE ]] || ssh-keygen -q -t ed25519 -N "" -C github-actions -f "$CLAVE"
touch /home/deploy/.ssh/authorized_keys
grep -qxF "$(cat $CLAVE.pub)" /home/deploy/.ssh/authorized_keys || cat "$CLAVE.pub" >> /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys
# Una sola clave de servidor: así la huella que se guarda en GitHub es siempre la misma.
cat > /etc/ssh/sshd_config.d/10-decojerry.conf <<SSH
PermitRootLogin prohibit-password
HostKey /etc/ssh/ssh_host_ed25519_key
SSH
mkdir -p /run/sshd && sshd -t && systemctl restart ssh

echo "==> Archivos y contraseñas en $DIR"
mkdir -p "$DIR"/{secrets,db/init,backups}
cd "$DIR"
curl -fsSL "$REPO/deploy/docker-compose.prod.yml" -o docker-compose.prod.yml
curl -fsSL "$REPO/deploy/Caddyfile" -o Caddyfile
curl -fsSL "$REPO/scripts/backup_bd.sh" -o backup_bd.sh
curl -fsSL "$REPO/db/init/01_usuarios_bd.sh" -o db/init/01_usuarios_bd.sh
for n in db_root_password db_app_password db_migra_password db_backup_password db_heidi_password; do
  [[ -s secrets/$n.txt ]] || openssl rand -hex 24 | tr -d '\n' > "secrets/$n.txt"
done
# Vacío hasta que se autorice Google Drive; Docker necesita que el archivo exista.
[[ -e secrets/google_token.json ]] || echo '{}' > secrets/google_token.json

if [[ ! -f .env ]]; then
  read -rsp "Pega la clave de Groq (no se verá al pegarla) y pulsa Intro: " LLM_API_KEY < /dev/tty; echo
  (umask 077; cat > .env <<ENV
LLM_API_KEY='$LLM_API_KEY'
DB_USER=carp_app
DB_PASSWORD=$(cat secrets/db_app_password.txt)
COOKIE_SECURE=true
ADMIN_HOST=$DOMINIO
DRIVE_ROOT_FOLDER_ID=
ENV
  )
else
  sed -i "s/^ADMIN_HOST=.*/ADMIN_HOST=$DOMINIO/" .env
fi

chown -R deploy:deploy "$DIR"
chmod 700 secrets backup_bd.sh backups && chmod 600 secrets/* .env
chmod 755 db/init/01_usuarios_bd.sh
# El contenedor de la base de datos y el de la app leen estos archivos con sus propios usuarios.
chmod 644 secrets/db_*.txt
chown 1000:1000 secrets/google_token.json

echo "15 3 * * * $DIR/backup_bd.sh >> $DIR/backups/backup.log 2>&1" | crontab -u deploy -

echo "==> Base de datos y servidor web"
runuser -u deploy -- docker compose -f docker-compose.prod.yml up -d --wait db
runuser -u deploy -- docker compose -f docker-compose.prod.yml up -d caddy

IP=$(curl -4fsS https://api.ipify.org || hostname -I | awk '{print $1}')
HUELLA=$(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub | awk '{print $2}')
cat <<FIN

================ SERVIDOR LISTO ================
Pega estos tres secretos en GitHub (Settings > Environments > production). No los envíes por chat.

VPS_HOST
$IP

VPS_SSH_FINGERPRINT
$HUELLA

VPS_SSH_KEY (todo, incluidas las líneas BEGIN y END)
$(cat $CLAVE)

DNS del dominio: registros A de "$DOMINIO" y "www" hacia $IP
================================================
FIN
