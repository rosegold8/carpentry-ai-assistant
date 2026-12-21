"""CRUD genérico: /admin/{recurso}, /nuevo, /{id}, /{id}/editar, /{id}/borrar."""

from datetime import date
from decimal import Decimal
from math import ceil

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select

from ...db import get_db
from .. import repositorio as repo
from ..envio import datos_whatsapp
from ..modelos import TIPOS_DOCUMENTO, Cliente, PresupuestoDetalle
from ..pdf_presupuesto import generar_pdf
from ..plantillas import render
from ..recursos import Recurso
from ..seguridad import cualquiera, leer_form, solo_admin

router = APIRouter()


def destino_seguro(texto: str | None, defecto: str) -> str:
    """Solo redirige dentro del panel (evita redirecciones abiertas)."""
    if texto and texto.startswith("/admin") and not texto.startswith("//") and "\\" not in texto:
        return texto
    return defecto


def _con_msg(url: str, msg: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}msg={msg}"


def opciones_filtros(db, rec: Recurso) -> dict[str, list[tuple[str, str]]]:
    resultado = {}
    for nombre in rec.filtros:
        campo = rec.campos_por_nombre[nombre]
        if campo.tipo == "opciones":
            resultado[nombre] = [(o, o.replace("_", " ").capitalize()) for o in campo.opciones]
        elif campo.tipo == "booleano":
            resultado[nombre] = [("1", "Sí"), ("0", "No")]
        elif campo.tipo == "ref":
            resultado[nombre] = [(str(i), t) for i, t in repo.opciones_ref(db, rec)[nombre]]
        else:  # texto: valores distintos que existen (p. ej. ciudades)
            col = getattr(rec.modelo, nombre)
            valores = db.scalars(select(col).where(col.is_not(None)).distinct().order_by(col).limit(200)).all()
            resultado[nombre] = [(v, v) for v in valores]
    return resultado


def _valores_de(rec: Recurso, registro) -> dict[str, object]:
    valores = {}
    for c in rec.campos:
        v = getattr(registro, c.nombre)
        if c.tipo == "booleano":
            valores[c.nombre] = bool(v)
        elif isinstance(v, date):
            valores[c.nombre] = v.isoformat()
        elif isinstance(v, Decimal):
            valores[c.nombre] = f"{v:.2f}"
        else:
            valores[c.nombre] = "" if v is None else str(v)
    return valores


def _valores_iniciales(request: Request, rec: Recurso) -> dict[str, object]:
    valores = {}
    for c in rec.campos:
        if c.nombre in request.query_params:
            valores[c.nombre] = request.query_params[c.nombre]  # p. ej. ?cliente_id=3
        elif c.tipo == "booleano":
            valores[c.nombre] = True
        elif c.tipo == "fecha" and c.requerido:
            valores[c.nombre] = date.today().isoformat()
        elif c.tipo == "opciones" and c.requerido:
            valores[c.nombre] = c.opciones[0]
        else:
            valores[c.nombre] = ""
    return valores


def _form(request, sesion, db, rec, valores, errores=None, registro=None, error=None, volver=""):
    return render(request, "formulario.html", sesion, status_code=400 if errores or error else 200,
                  rec=rec, valores=valores, errores=errores or {}, registro=registro, error=error,
                  opciones=repo.opciones_ref(db, rec), volver=volver)


@router.get("/{recurso}")
def lista(request: Request, recurso: str, q: str = "", orden: str = "", pagina: int = 1,
          sesion=Depends(cualquiera), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    filtros = {f: request.query_params.get(f, "") for f in rec.filtros}
    filas, total = repo.listar(db, rec, q, filtros, orden, pagina)
    return render(request, "lista.html", sesion, rec=rec, filas=filas, total=total, q=q,
                  filtros=filtros, orden=orden or rec.orden, pagina=max(1, pagina),
                  paginas=max(1, ceil(total / repo.POR_PAGINA)), refs=repo.etiquetas_ref(db, rec, filas),
                  opciones_filtro=opciones_filtros(db, rec))


@router.get("/{recurso}/nuevo")
def nuevo(request: Request, recurso: str, volver: str = "", sesion=Depends(cualquiera), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    return _form(request, sesion, db, rec, _valores_iniciales(request, rec), volver=destino_seguro(volver, ""))


@router.post("/{recurso}/nuevo")
def crear(request: Request, recurso: str, sesion=Depends(cualquiera), form=Depends(leer_form),
          db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    volver = destino_seguro(form.get("volver"), "")
    datos, errores = repo.convertir(db, rec, form)
    if errores:
        return _form(request, sesion, db, rec, dict(form), errores, volver=volver)
    try:
        registro = repo.guardar(db, rec, None, datos, usuario_id=sesion.usuario.id)
    except repo.ErrorGuardado as error:
        return _form(request, sesion, db, rec, dict(form), error=str(error), volver=volver)
    return RedirectResponse(_con_msg(volver or f"/admin/{rec.nombre}/{registro.id}", "creado"), 303)


@router.get("/{recurso}/{registro_id}")
def detalle(request: Request, recurso: str, registro_id: int, sesion=Depends(cualquiera),
            db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    registro = repo.obtener_o_404(db, rec, registro_id)
    documentos = repo.documentos_de(db, rec.entidad, registro.id) if rec.entidad else []
    whatsapp = datos_whatsapp(db, registro) if rec.nombre == "presupuestos" else None
    return render(request, "detalle.html", sesion, rec=rec, registro=registro,
                  refs=repo.etiquetas_ref(db, rec, [registro]), hijos=repo.hijos_de(db, rec, registro),
                  documentos=documentos, tipos_documento=TIPOS_DOCUMENTO, whatsapp=whatsapp)


@router.get("/{recurso}/{registro_id}/editar")
def editar(request: Request, recurso: str, registro_id: int, volver: str = "",
           sesion=Depends(cualquiera), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    registro = repo.obtener_o_404(db, rec, registro_id)
    return _form(request, sesion, db, rec, _valores_de(rec, registro), registro=registro,
                 volver=destino_seguro(volver, ""))


@router.post("/{recurso}/{registro_id}/editar")
def actualizar(request: Request, recurso: str, registro_id: int, sesion=Depends(cualquiera),
               form=Depends(leer_form), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    registro = repo.obtener_o_404(db, rec, registro_id)
    volver = destino_seguro(form.get("volver"), "")
    datos, errores = repo.convertir(db, rec, form)
    if errores:
        return _form(request, sesion, db, rec, dict(form), errores, registro=registro, volver=volver)
    try:
        repo.guardar(db, rec, registro, datos)
    except repo.ErrorGuardado as error:
        return _form(request, sesion, db, rec, dict(form), registro=registro, error=str(error), volver=volver)
    return RedirectResponse(_con_msg(volver or f"/admin/{rec.nombre}/{registro.id}", "guardado"), 303)


@router.get("/presupuestos/{registro_id}/pdf")
def presupuesto_pdf(registro_id: int, descargar: bool = False, sesion=Depends(cualquiera),
                    db=Depends(get_db)):
    """PDF del presupuesto (plantilla formato C) para revisarlo o enviarlo al cliente."""
    rec = repo.recurso_o_404("presupuestos")
    registro = repo.obtener_o_404(db, rec, registro_id)
    lineas = db.scalars(select(PresupuestoDetalle).where(PresupuestoDetalle.presupuesto_id == registro.id)
                        .order_by(PresupuestoDetalle.id)).all()
    contenido = generar_pdf(registro, db.get(Cliente, registro.cliente_id), lineas)
    nombre = f"Cotizacion_DecoJerry_{registro.numero}.pdf"
    modo = "attachment" if descargar else "inline"
    return Response(contenido, media_type="application/pdf",
                    headers={"Content-Disposition": f'{modo}; filename="{nombre}"',
                             "Cache-Control": "no-store"})


@router.post("/presupuestos/{registro_id}/enviado")
def marcar_enviado(registro_id: int, sesion=Depends(cualquiera), form=Depends(leer_form),
                   db=Depends(get_db)):
    """Tras enviarlo por WhatsApp: el borrador pasa a «enviado»."""
    rec = repo.recurso_o_404("presupuestos")
    registro = repo.obtener_o_404(db, rec, registro_id)
    if registro.estado == "borrador":
        registro.estado = "enviado"
        db.commit()
    return RedirectResponse(_con_msg(f"/admin/presupuestos/{registro.id}", "enviado"), 303)


@router.post("/{recurso}/{registro_id}/borrar")
def borrar(request: Request, recurso: str, registro_id: int, sesion=Depends(solo_admin),
           form=Depends(leer_form), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    registro = repo.obtener_o_404(db, rec, registro_id)
    volver = destino_seguro(form.get("volver"), f"/admin/{rec.nombre}")
    try:
        repo.borrar(db, rec, registro)
    except repo.ErrorGuardado as error:
        documentos = repo.documentos_de(db, rec.entidad, registro.id) if rec.entidad else []
        return render(request, "detalle.html", sesion, status_code=409, rec=rec, registro=registro,
                      refs=repo.etiquetas_ref(db, rec, [registro]), hijos=repo.hijos_de(db, rec, registro),
                      documentos=documentos, tipos_documento=TIPOS_DOCUMENTO, error=str(error))
    return RedirectResponse(_con_msg(volver, "borrado"), 303)
