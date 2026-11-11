"""/admin/usuarios con las reglas de rol.

- admin: gestiona a todos (no puede quitarse su rol, desactivarse ni borrarse a sí mismo).
- editor: crea, edita y desactiva editores; no crea admins, no toca a un admin ni cambia su rol.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from ...db import get_db
from .. import seguridad as seg
from ..modelos import ROLES, Usuario
from ..plantillas import render
from ..repositorio import EMAIL

router = APIRouter()


def puede_gestionar(actor: Usuario, objetivo: Usuario | None) -> bool:
    if actor.rol == "admin":
        return True
    return objetivo is None or objetivo.rol == "editor"


def roles_asignables(actor: Usuario, objetivo: Usuario | None) -> tuple[str, ...]:
    if objetivo is not None and objetivo.id == actor.id:
        return (actor.rol,)  # nadie cambia su propio rol
    return ROLES if actor.rol == "admin" else ("editor",)


def _obtener(db, usuario_id: int) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(404, "Usuario no encontrado")
    return usuario


def _validar(db, form, actor: Usuario, objetivo: Usuario | None) -> tuple[dict, dict]:
    errores, datos = {}, {}
    datos["email"] = str(form.get("email") or "").strip().lower()
    datos["nombre"] = str(form.get("nombre") or "").strip()
    datos["rol"] = str(form.get("rol") or "editor")
    datos["activo"] = form.get("activo") in ("1", "on", "true")
    password = str(form.get("password") or "")

    if not EMAIL.match(datos["email"]) or len(datos["email"]) > 190:
        errores["email"] = "Email no válido"
    elif db.scalar(select(Usuario.id).where(Usuario.email == datos["email"],
                                            Usuario.id != (objetivo.id if objetivo else 0))):
        errores["email"] = "Ya existe un usuario con ese email"
    if not datos["nombre"] or len(datos["nombre"]) > 120:
        errores["nombre"] = "Obligatorio (máximo 120 caracteres)"
    if datos["rol"] not in roles_asignables(actor, objetivo):
        errores["rol"] = "No puedes asignar ese rol"
    if objetivo is not None and objetivo.id == actor.id and not datos["activo"]:
        errores["activo"] = "No puedes desactivarte a ti mismo"
    if password or objetivo is None:
        mensaje = seg.validar_password(password)
        if mensaje:
            errores["password"] = mensaje
        elif password != str(form.get("password2") or ""):
            errores["password2"] = "Las contraseñas no coinciden"
        else:
            datos["password_hash"] = seg.hash_password(password)
    return datos, errores


def _form(request, sesion, objetivo, valores, errores=None):
    return render(request, "usuario_form.html", sesion, status_code=400 if errores else 200,
                  objetivo=objetivo, valores=valores, errores=errores or {},
                  roles=roles_asignables(sesion.usuario, objetivo))


@router.get("/usuarios")
def lista(request: Request, sesion=Depends(seg.cualquiera), db=Depends(get_db)):
    usuarios = db.scalars(select(Usuario).order_by(Usuario.activo.desc(), Usuario.nombre)).all()
    return render(request, "usuarios.html", sesion, usuarios=usuarios,
                  puede=lambda u: puede_gestionar(sesion.usuario, u))


@router.get("/usuarios/nuevo")
def nuevo(request: Request, sesion=Depends(seg.cualquiera)):
    return _form(request, sesion, None, {"rol": "editor", "activo": True})


@router.post("/usuarios/nuevo")
def crear(request: Request, sesion=Depends(seg.cualquiera), form=Depends(seg.leer_form),
          db=Depends(get_db)):
    datos, errores = _validar(db, form, sesion.usuario, None)
    if errores:
        return _form(request, sesion, None, dict(form), errores)
    db.add(Usuario(**datos))
    db.commit()
    return RedirectResponse("/admin/usuarios?msg=creado", status_code=303)


@router.get("/usuarios/{usuario_id}/editar")
def editar(request: Request, usuario_id: int, sesion=Depends(seg.cualquiera), db=Depends(get_db)):
    objetivo = _obtener(db, usuario_id)
    if not puede_gestionar(sesion.usuario, objetivo):
        raise HTTPException(403, "Un editor no puede modificar a un administrador")
    return _form(request, sesion, objetivo, {"email": objetivo.email, "nombre": objetivo.nombre,
                                             "rol": objetivo.rol, "activo": objetivo.activo})


@router.post("/usuarios/{usuario_id}/editar")
def actualizar(request: Request, usuario_id: int, sesion=Depends(seg.cualquiera),
               form=Depends(seg.leer_form), db=Depends(get_db)):
    objetivo = _obtener(db, usuario_id)
    if not puede_gestionar(sesion.usuario, objetivo):
        raise HTTPException(403, "Un editor no puede modificar a un administrador")
    datos, errores = _validar(db, form, sesion.usuario, objetivo)
    if errores:
        return _form(request, sesion, objetivo, dict(form), errores)
    cambia_acceso = "password_hash" in datos or not datos["activo"] or datos["rol"] != objetivo.rol
    for clave, valor in datos.items():
        setattr(objetivo, clave, valor)
    if cambia_acceso:  # cierra sus otras sesiones al instante
        seg.cerrar_sesiones_de(db, objetivo.id, salvo=sesion.token_hash)
    db.commit()
    return RedirectResponse("/admin/usuarios?msg=guardado", status_code=303)


@router.post("/usuarios/{usuario_id}/borrar")
def borrar(usuario_id: int, sesion=Depends(seg.solo_admin), db=Depends(get_db)):
    objetivo = _obtener(db, usuario_id)
    if objetivo.id == sesion.usuario.id:
        raise HTTPException(400, "No puedes borrarte a ti mismo")
    db.delete(objetivo)
    db.commit()
    return RedirectResponse("/admin/usuarios?msg=borrado", status_code=303)
