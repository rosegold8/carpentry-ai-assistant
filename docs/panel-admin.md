# Panel /admin · carpentry-ai-assistant

Implementación del panel de gestión con MariaDB, Google Drive y despliegue en un VPS.
Rama `feature/admin-mariadb-drive` · 10 de noviembre de 2026.

## Resumen

El panel es un paquete nuevo, `src/carpinteria/admin/`, montado en `/admin` dentro de la misma app FastAPI.
Usa MariaDB 11.4 (base `Database_Carpentry`) y guarda los archivos en Google Drive con OAuth.
La web pública (`/`, `/catalogo`, `/preguntar`, `/salud`) no toca la base de datos y sigue
funcionando aunque MariaDB o Drive fallen. La excepción es `POST /solicitudes` (formulario «Pide tu presupuesto»),
que guarda la solicitud como presupuesto en borrador; si la BD no responde, devuelve 503 y pide escribir por WhatsApp.

| Qué | Estado |
| --- | --- |
| Login, sesiones en BD, CSRF, bloqueo por intentos, roles `admin` / `editor` | Hecho y probado |
| CRUD de las 12 tablas de negocio con búsqueda, filtros, orden y paginación | Hecho y probado |
| Gestión de usuarios con las reglas de rol | Hecho y probado |
| Subir, abrir y desvincular archivos de Drive | Hecho y probado con un Drive simulado |
| Migración Alembic `0001` (14 tablas + `sesiones` + `intentos_login`) | Probada en MariaDB 11.4 |
| Scripts: `crear_admin`, `drive_autorizar`, `subir_backup`, `backup_bd.sh` | Hecho |
| Dockerfile, `docker-compose.yml`, `deploy/` (compose de producción y Caddy) | Escrito; imagen sin construir aquí (ver "Pendiente") |
| CI/CD en GitHub Actions (pruebas con MariaDB, imagen en GHCR, despliegue sin cortes) | Escrito; se ejecutará al hacer push |
| 2FA (TOTP) | **No implementado** (ver "Cambios respecto a la guía") |

**Pruebas:** 58 pruebas pasan en SQLite (local) y las mismas 58 contra una MariaDB 11.4 real. Además se
comprobó a mano con el servidor arrancado: login, inicio, listados, búsqueda, crear un presupuesto con su
línea (numeración `P-2026-0003`, total 387,20 recalculado) y cabeceras de seguridad.

## Cambios respecto a la guía original

| Tema | Guía | Implementado | Por qué |
| --- | --- | --- | --- |
| Script de usuarios de la BD | `db/init/01_usuarios_bd.sql` en un sitio y `.sh` en otro | **`db/init/01_usuarios_bd.sh`** | Tiene que leer las contraseñas de los secretos de Docker (`/run/secrets/...`); un `.sql` no puede leer archivos ni variables. |
| Secreto de HeidiSQL | Explicado aparte, faltaba en el YAML | `db_heidi_password` y `MARIADB_ROOT_HOST: localhost` ya están en `deploy/docker-compose.prod.yml` | Sin él, el script de usuarios fallaba al crear el volumen. |
| `scripts/subir_backup.py` | Se usaba pero no existía | **Creado**: sube la copia a Drive/*Copias BD*, rechaza copias vacías y envía a la papelera las de más de 30 días (`DRIVE_BACKUP_DIAS`) | Copia fuera del servidor sin acumular archivos para siempre. |
| Fechas | `datetime.utcnow()` | **`datetime.now(timezone.utc)`** en todo el código | `utcnow()` está obsoleto desde Python 3.12. Las columnas usan un tipo `FechaHoraUTC` que guarda UTC en `DATETIME` y lo devuelve con zona, así no se mezclan fechas con y sin zona. |
| 2FA | TOTP obligatorio para `admin` | **Sin 2FA** (sin `pyotp`, sin columna `totp_secreto`) | Pediste no implementarlo si no era necesario. Las demás medidas (argon2id, bloqueo, sesiones revocables, HTTPS) cubren el riesgo básico. Se puede añadir más adelante con una migración nueva. |
| `dependencias.py` | Archivo separado | Dentro de `seguridad.py` (`cualquiera`, `solo_admin`, `requiere_rol`) | Evita un archivo con dos funciones. |
| Comprobación de `Origin` | Solo con `COOKIE_SECURE` | Siempre: se acepta el propio host y `https://ADMIN_HOST` | También protege en local. |
| Panel antiguo (SQLite) | `admin.py`, `clientes.py`, `data/clientes.sql` | **Eliminados** | Los sustituye el paquete `admin/` con MariaDB. |
| Carpeta de Drive para compras | `CARPETA_POR_TIPO["compra"]` (no era un tipo válido) | Todo lo de compras y proveedores va a *Compras* | Corrige la asignación. |

## Estructura

```text
src/carpinteria/
├── api.py                 monta /admin/static, el router y las cabeceras de seguridad
├── config.py              variables DB_*, panel y Drive
├── db.py                  motor SQLAlchemy perezoso y una sesión por petición
└── admin/
    ├── __init__.py        router = APIRouter(prefix="/admin", include_in_schema=False)
    ├── modelos.py         16 tablas (SQLAlchemy 2) y el tipo FechaHoraUTC
    ├── recursos.py        definición del CRUD de cada tabla (campos, búsqueda, filtros, hijos)
    ├── repositorio.py     listar, validar, guardar, borrar, numeración y totales
    ├── seguridad.py       argon2id, sesiones, CSRF, intentos, roles
    ├── cabeceras.py       X-Frame-Options, CSP, no-store, noindex
    ├── drive.py           cliente de Google Drive
    ├── plantillas.py      Jinja2, formato de números y fechas, avisos
    ├── rutas/             auth, panel, crud, usuarios, documentos
    ├── templates/         base, login, panel, lista, formulario, detalle, usuarios, usuario_form
    └── static/            admin.css (modo claro y oscuro, móvil), admin.js
migrations/                Alembic: env.py y versions/0001_esquema_inicial_fase_1.py
db/init/01_usuarios_bd.sh  usuarios de MariaDB con permisos mínimos (primer arranque)
db/seed/clientes_ficticios.sql   5 clientes ficticios e IVA 21 / 10 / 4 %
scripts/                   crear_admin.py, drive_autorizar.py, subir_backup.py, backup_bd.sh
deploy/                    docker-compose.prod.yml, Caddyfile
.github/workflows/ci-cd.yml   sustituye a tests.yml
tests/                     test_admin_auth.py, test_admin_crud.py, test_drive.py (+ las pruebas que ya había)
```

## Qué hace el panel

**Inicio (`/admin`).** Clientes, presupuestos abiertos (borrador o enviado) con su importe, facturado en el año
(sin anuladas), pendiente de cobro, últimos presupuestos, facturas sin cobrar y stock del catálogo.

**Secciones.** Clientes, Contactos, Direcciones, Productos, Impuestos, Presupuestos, Facturas, Contratos,
Proveedores y Compras. Las líneas de presupuesto y de compra se gestionan desde la ficha de su presupuesto o compra.
Cada sección tiene:

- Listado con buscador, filtros (ciudad, estado, cliente…), orden por columna y 25 filas por página.
- Ficha con sus registros relacionados (por ejemplo, un cliente muestra contactos, direcciones, presupuestos,
  facturas y contratos) y botón *Añadir* que vuelve a la ficha al guardar.
- Formulario con validación (obligatorios, email, números con coma o punto, fechas, opciones, claves foráneas).

**Reglas automáticas.**

- Presupuestos y facturas se numeran solos si el número se deja vacío: `P-2026-0001`, `F-2026-0001`.
- El total del presupuesto se recalcula con sus líneas (cantidad × precio × (1 + IVA)); el de la compra, igual sin IVA.
- El total de la factura, si se deja vacío, es base + impuesto.
- No se puede borrar un registro del que dependen otros (p. ej. un cliente con presupuestos) ni uno con archivos
  vinculados; el panel lo explica en lugar de dar un error.

**Archivos de Drive.** En la ficha de clientes, presupuestos, facturas, contratos, proveedores y compras:

| Tipo | Carpeta en Drive |
| --- | --- |
| PDF de presupuesto | Presupuestos |
| PDF de factura | Facturas |
| Contrato | Contratos |
| Foto | Fotos de trabajos |
| Otro (de un cliente) | Clientes / `00001 - Nombre` (se crea sola) |
| Cualquiera de compras o proveedores | Compras |

Solo se aceptan PDF, JPG, PNG y WEBP, comprobando la firma real del archivo, hasta `DRIVE_MAX_MB` (20 MB).
"Abrir" descarga a través de la app (los usuarios no necesitan acceso al Drive). "Desvincular" (solo `admin`)
envía el archivo a la papelera de Drive, recuperable 30 días.

## Seguridad

| Medida | Cómo |
| --- | --- |
| Contraseñas | argon2id, mínimo 12 caracteres; se re-hashean solas si cambian los parámetros |
| Sesión | Token aleatorio en la cookie `admin_sid` (`HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/admin`, 8 h); en la BD solo su SHA-256 |
| Revocación | Logout, desactivar un usuario o cambiarle la contraseña o el rol cierra sus sesiones al instante |
| CSRF | Token por sesión en cada formulario + comprobación de `Origin` en todo POST |
| Intentos | 5 fallos por email + IP o 20 por IP en 15 min → bloqueo de 15 min; mismo mensaje exista o no el email |
| SQL | Todo con SQLAlchemy y parámetros; orden y filtros validados contra la lista de `recursos.py` |
| HTML | Jinja2 escapa todo; CSP sin scripts ni estilos en línea |
| Cabeceras | `X-Frame-Options: DENY`, CSP, `Cache-Control: no-store`, `X-Robots-Tag: noindex`, `nosniff` |
| Redirecciones | El parámetro `volver` solo acepta rutas que empiezan por `/admin` |
| Documentación | Las rutas del panel no aparecen en `/docs` |

**Permisos por rol**

| Acción | admin | editor |
| --- | --- | --- |
| Ver, buscar, crear y editar registros | Sí | Sí |
| Borrar registros | Sí | No |
| Subir y abrir archivos | Sí | Sí |
| Desvincular archivos | Sí | No |
| Gestionar usuarios | Todos (no puede quitarse su rol, desactivarse ni borrarse) | Crea, edita y desactiva **editores**; no crea admins ni toca a un admin |

## Puesta en marcha en tu PC

```powershell
cd D:\ProyectosRS\carpentry-main
.venv\Scripts\activate
copy .env.example .env
```

En `.env`: `DB_PASSWORD` de tu usuario local, `COOKIE_SECURE=false` y, si quieres probar Drive,
`DRIVE_ROOT_FOLDER_ID` (paso 6).

En HeidiSQL (root, `127.0.0.1:3306`):

```sql
CREATE DATABASE `Database_Carpentry` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'carp_app'@'localhost' IDENTIFIED BY 'una-clave-local';
GRANT SELECT, INSERT, UPDATE, DELETE ON `Database_Carpentry`.* TO 'carp_app'@'localhost';
```

Crear las tablas (con un usuario con permisos DDL), cargar los datos de ejemplo y el primer admin:

```powershell
$env:DB_USER="root"; $env:DB_PASSWORD="tu-clave-root"; alembic upgrade head; Remove-Item Env:DB_USER, Env:DB_PASSWORD
```

```powershell
python -m scripts.crear_admin --email tu-correo@example.com --nombre "GV"
```

Ejecuta `db/seed/clientes_ficticios.sql` desde HeidiSQL y arranca:

```powershell
uvicorn carpinteria.api:app --reload --app-dir src
```

Abre http://localhost:8000/admin. Con Docker en lugar de uvicorn: `docker compose up -d --build`
(se conecta a la MariaDB de Windows por `host.docker.internal`; crea el usuario como `'carp_app'@'%'`).

Pruebas:

```powershell
pytest -q
```

## Despliegue en el VPS

**Forma rápida.** `scripts/preparar_vps.sh` hace los pasos 1, 3, 5 (salvo crear el admin) y 7 en un Ubuntu 24.04 vacío:

```bash
curl -fsSL https://raw.githubusercontent.com/rosegold8/carpentry-ai-assistant/main/scripts/preparar_vps.sh -o preparar.sh
sudo bash preparar.sh midominio.com
```

Pide la clave de Groq y al final muestra los tres secretos para el entorno **production** de GitHub. Con los
secretos puestos y el DNS (`@` y `www`) apuntando a la IP, vuelve a ejecutar el último *CI/CD* de `main` y la web
queda publicada. Después, en el VPS, crea el usuario del panel:

```bash
sudo -iu deploy
cd /opt/carpinteria
docker compose -f docker-compose.prod.yml exec app python -m scripts.crear_admin --email tu-correo@example.com --nombre "Tu nombre"
```

Drive (paso 4) puede esperar: la web y el panel funcionan sin él, solo faltan los archivos y la copia externa.

**Paso a paso manual** (referencia):

1. **Servidor.** Hetzner CX23 con Ubuntu 24.04, firewall de Hetzner con 22, 80, 443 TCP y 443 UDP, usuario
   `deploy` sin acceso de `root` por SSH, Docker, `fail2ban`, `unattended-upgrades` y el plugin `docker rollout`.
2. **Dominio.** Registros DNS `A` de `@` y `www` hacia la IP del VPS y `ADMIN_HOST` en el `.env` del VPS
   (el `Caddyfile` lo toma de ahí).
3. **Secretos** en `/opt/carpinteria/secrets/` (`chmod 700`), cinco contraseñas de la BD:

   ```bash
   cd /opt/carpinteria && mkdir -p secrets && chmod 700 secrets
   for n in db_root_password db_app_password db_migra_password db_backup_password db_heidi_password; do
     openssl rand -base64 32 | tr -d '/+=' > secrets/$n.txt
   done
   chmod 600 secrets/*.txt
   ```

   Y `/opt/carpinteria/.env` (`chmod 600`) con `LLM_API_KEY`, `DB_USER=carp_app`,
   `DB_PASSWORD=<contenido de secrets/db_app_password.txt>`, `COOKIE_SECURE=true`, `ADMIN_HOST` y
   `DRIVE_ROOT_FOLDER_ID`.
4. **Token de Drive** (en tu PC, una vez): crea el proyecto en Google Cloud con la cuenta dueña del Drive,
   habilita Drive API, publica la app (*En producción*, para que el token no caduque a los 7 días), permiso
   `https://www.googleapis.com/auth/drive`, cliente *App de escritorio* → `secrets\client_secret.json`. Luego:

   ```powershell
   python scripts\drive_autorizar.py
   ```

   ```powershell
   scp secrets\google_token.json deploy@TU_IP_VPS:/opt/carpinteria/secrets/
   ```

   En el VPS: `sudo chown 1000:1000 secrets/google_token.json && sudo chmod 600 secrets/google_token.json`
   (el contenedor corre con el uid 1000).
5. **Primer arranque** (una vez):

   ```bash
   # Desde tu PC
   scp db/init/01_usuarios_bd.sh deploy/docker-compose.prod.yml deploy/Caddyfile scripts/backup_bd.sh deploy@TU_IP_VPS:/tmp/
   # En el VPS
   cd /opt/carpinteria && mkdir -p db/init backups
   mv /tmp/01_usuarios_bd.sh db/init/ && chmod +x db/init/01_usuarios_bd.sh
   mv /tmp/docker-compose.prod.yml /tmp/Caddyfile /tmp/backup_bd.sh . && chmod 700 backup_bd.sh
   C="docker compose -f docker-compose.prod.yml"
   $C up -d db caddy
   $C run --rm -e DB_USER=carp_migra -e DB_PASSWORD="$(cat secrets/db_migra_password.txt)" app alembic upgrade head
   $C up -d app
   $C run --rm app python -m scripts.crear_admin --email tu-correo@example.com --nombre "GV"
   ```

   Los clientes de ejemplo se cargan con HeidiSQL por el túnel (ejecutando `db/seed/clientes_ficticios.sql`).
6. **HeidiSQL por túnel SSH:** tipo *MariaDB or MySQL (SSH tunnel)*, servidor `127.0.0.1`, puerto `3307`,
   usuario `carp_heidi` (contraseña de `secrets/db_heidi_password.txt`), y en la pestaña SSH el host del VPS,
   usuario `deploy` y tu clave privada.
7. **Copias:** `crontab -e` como `deploy` y añade
   `15 3 * * * /opt/carpinteria/backup_bd.sh >> /opt/carpinteria/backups/backup.log 2>&1`.
   Cada noche: volcado comprimido, 14 días en el VPS y copia en Drive/*Copias BD* (30 días).
8. **GitHub** (`rosegold8/carpentry-ai-assistant` → Settings → Secrets and variables → Actions): `VPS_HOST`,
   `VPS_SSH_KEY` (clave solo para desplegar) y `VPS_SSH_FINGERPRINT`. Crea el entorno **production** si quieres
   aprobar cada despliegue. El propio despliegue inicia sesión en GHCR con un token temporal.

A partir de ahí, cada push a `main`: pruebas con MariaDB real → imagen en GHCR → migración con `carp_migra` →
`docker rollout` (sin cortes) → recarga de Caddy → comprobación de `/salud`. Para volver atrás:
`export APP_TAG=<sha anterior> && docker rollout -f docker-compose.prod.yml app`.

## Pendiente

- [ ] **Commit y push.** Los cambios están en la rama `feature/admin-mariadb-drive` de `D:\ProyectosRS\carpentry-main`, sin commit.
- [ ] **Construir la imagen Docker.** No se pudo comprobar aquí: el disco C: tiene 0,6 GB libres y Docker Desktop
      no puede escribir. Libera espacio en C: (o mueve los datos de Docker Desktop a D:) y ejecuta `docker build .`.
      De todos modos, GitHub Actions la construye en cada push.
- [ ] **Dominio** para HTTPS y `ADMIN_HOST`.
- [ ] **Capturas** del panel nuevo: `docs/screenshots/admin*.png` son del panel antiguo y ya no se enlazan en el README.
- [ ] Fase 2: `factura_detalles`, `pagos_cliente`, `trabajos` y, si se decide, 2FA.

## Checklist de seguridad antes de abrir /admin

- [ ] `.env`, `secrets/` y `backups/` fuera de git y de la imagen (ya en `.gitignore` y `.dockerignore`).
- [ ] `docker run --rm ghcr.io/rosegold8/carpentry-ai-assistant:latest ls -la /app` no muestra `.env` ni `secrets`.
- [ ] Si alguna clave (Groq, BD) se subió alguna vez a git, rotarla.
- [ ] Verificación en dos pasos en la cuenta de Google dueña del Drive; `client_secret.json` solo en tu PC.
- [ ] Ninguna carpeta del Drive compartida con "Cualquier persona con el enlace".
- [ ] SSH solo con clave, firewall de Hetzner con 22, 80 y 443.
- [ ] Probar una restauración de copia al mes en una base de pruebas.
- [ ] Copia semanal del Drive a tu PC con `rclone` (solo lectura).
- [ ] Opcional: `bandit -r src` y `pip-audit` en el job de pruebas; Dependabot activado.
