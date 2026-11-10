"""/admin/login y /admin/logout."""

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from ...db import get_db
from .. import seguridad as seg
from ..plantillas import render

router = APIRouter()
ERROR_LOGIN = "Email o contraseña incorrectos"  # nunca revela si el email existe


@router.get("/login")
def formulario_login(request: Request):
    return render(request, "login.html")


@router.post("/login")
def login(request: Request, email: str = Form(..., max_length=190),
          password: str = Form(..., max_length=256), db=Depends(get_db)):
    if not seg.origen_permitido(request):
        raise HTTPException(403, "Origen no permitido")
    email = email.strip().lower()
    ip = seg.ip_cliente(request)
    if seg.bloqueado(db, email, ip):
        return render(request, "login.html", status_code=429, email=email,
                      error="Demasiados intentos fallidos. Espera 15 minutos.")
    usuario = seg.autenticar(db, email, password, ip)
    if usuario is None:
        return render(request, "login.html", status_code=400, email=email, error=ERROR_LOGIN)
    seg.limpiar_caducados(db)
    respuesta = RedirectResponse("/admin", status_code=303)
    seg.abrir_sesion(db, respuesta, usuario, ip)
    return respuesta


@router.post("/logout")
def logout(sesion=Depends(seg.cualquiera), db=Depends(get_db)):
    respuesta = RedirectResponse("/admin/login", status_code=303)
    seg.cerrar_sesion(db, respuesta, sesion)
    return respuesta
