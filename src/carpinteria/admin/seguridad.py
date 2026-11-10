"""Contraseñas, sesiones en BD, CSRF, límite de intentos y roles del panel /admin."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select

from .. import config
from ..db import get_db
from .modelos import IntentoLogin, Sesion, Usuario

ph = PasswordHasher()  # argon2id
HASH_FALSO = ph.hash("no-existe")  # mismo tiempo de respuesta si el email no existe
COOKIE = "admin_sid"
MIN_PASSWORD = 12
FALLOS_POR_USUARIO, FALLOS_POR_IP, VENTANA_MIN = 5, 20, 15


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _sha(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def ip_cliente(request: Request) -> str:
    # Uvicorn con --proxy-headers ya pone aquí la IP real que envía Caddy.
    return request.client.host if request.client else "desconocida"


# --- Contraseñas ---

def hash_password(password: str) -> str:
    return ph.hash(password)


def validar_password(password: str) -> str | None:
    """Devuelve un mensaje de error o None si la contraseña es aceptable."""
    if len(password) < MIN_PASSWORD:
        return f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres"
    if len(password) > 256:
        return "La contraseña es demasiado larga"
    return None


# --- Login ---

def bloqueado(db, email: str, ip: str) -> bool:
    desde = ahora() - timedelta(minutes=VENTANA_MIN)
    fallos = select(func.count()).select_from(IntentoLogin).where(
        IntentoLogin.exito.is_(False), IntentoLogin.creado_en >= desde)
    por_usuario = db.scalar(fallos.where(IntentoLogin.email == email, IntentoLogin.ip == ip))
    por_ip = db.scalar(fallos.where(IntentoLogin.ip == ip))
    return por_usuario >= FALLOS_POR_USUARIO or por_ip >= FALLOS_POR_IP


def autenticar(db, email: str, password: str, ip: str) -> Usuario | None:
    usuario = db.scalar(select(Usuario).where(Usuario.email == email, Usuario.activo.is_(True)))
    try:
        ph.verify(usuario.password_hash if usuario else HASH_FALSO, password)
        ok = usuario is not None
    except (VerificationError, InvalidHashError):
        ok = False
    db.add(IntentoLogin(email=email[:190], ip=ip, exito=ok))
    if ok:
        usuario.ultimo_acceso = ahora()
        if ph.check_needs_rehash(usuario.password_hash):
            usuario.password_hash = ph.hash(password)
    db.commit()
    return usuario if ok else None


def limpiar_caducados(db) -> None:
    """Borra sesiones caducadas e intentos de login de hace más de un día."""
    db.execute(delete(Sesion).where(Sesion.expira_en < ahora()))
    db.execute(delete(IntentoLogin).where(IntentoLogin.creado_en < ahora() - timedelta(days=1)))
    db.commit()


def abrir_sesion(db, response: Response, usuario: Usuario, ip: str) -> None:
    token = secrets.token_urlsafe(32)  # token nuevo en cada login: evita la fijación de sesión
    db.add(Sesion(token_hash=_sha(token), usuario_id=usuario.id, ip=ip,
                  csrf_token=secrets.token_hex(32),
                  expira_en=ahora() + timedelta(hours=config.SESSION_HOURS)))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=config.SESSION_HOURS * 3600, path="/admin",
                        httponly=True, secure=config.COOKIE_SECURE, samesite="strict")


def cerrar_sesion(db, response: Response, sesion: Sesion) -> None:
    db.execute(delete(Sesion).where(Sesion.token_hash == sesion.token_hash))
    db.commit()
    response.delete_cookie(COOKIE, path="/admin", httponly=True, secure=config.COOKIE_SECURE,
                           samesite="strict")


def cerrar_sesiones_de(db, usuario_id: int, salvo: str | None = None) -> None:
    """Cierra al instante las sesiones de un usuario (desactivado o con contraseña nueva)."""
    consulta = delete(Sesion).where(Sesion.usuario_id == usuario_id)
    if salvo:
        consulta = consulta.where(Sesion.token_hash != salvo)
    db.execute(consulta)


# --- Dependencias de FastAPI ---

def _a_login() -> HTTPException:
    return HTTPException(status_code=303, headers={"Location": "/admin/login"})


def sesion_actual(request: Request, db=Depends(get_db)) -> Sesion:
    token = request.cookies.get(COOKIE)
    sesion = db.get(Sesion, _sha(token)) if token else None
    if not sesion or sesion.expira_en < ahora() or not sesion.usuario.activo:
        raise _a_login()
    return sesion


def origen_permitido(request: Request) -> bool:
    """Comprueba la cabecera Origin en los POST (defensa extra contra CSRF)."""
    origen = request.headers.get("origin")
    if origen is None:
        return True  # navegadores antiguos: queda el token CSRF y SameSite=Strict
    permitidos = {f"{request.url.scheme}://{request.url.netloc}"}
    if config.ADMIN_HOST:
        permitidos.add(f"https://{config.ADMIN_HOST}")
    return origen in permitidos


async def leer_form(request: Request):
    """Formulario de la petición (Starlette lo guarda en caché: se puede leer varias veces)."""
    return await request.form()


async def verificar_csrf(request: Request, sesion: Sesion = Depends(sesion_actual)) -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if not origen_permitido(request):
            raise HTTPException(403, "Origen no permitido")
        enviado = (await request.form()).get("csrf_token", "")
        if not hmac.compare_digest(str(enviado), sesion.csrf_token):
            raise HTTPException(403, "Token CSRF no válido. Recarga la página e inténtalo de nuevo.")


def requiere_rol(*roles: str):
    """Dependencia: exige sesión válida, CSRF correcto en POST y uno de los roles."""
    def comprobar(sesion: Sesion = Depends(sesion_actual), _=Depends(verificar_csrf)) -> Sesion:
        if sesion.usuario.rol not in roles:
            raise HTTPException(403, "No tienes permiso para esta acción")
        return sesion
    return comprobar


cualquiera = requiere_rol("admin", "editor")
solo_admin = requiere_rol("admin")
