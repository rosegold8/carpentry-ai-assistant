"""Archivos de Google Drive: subir, abrir y desvincular (papelera)."""

import logging
import re
from pathlib import PurePath
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import RedirectResponse, Response

from ...db import get_db
from .. import drive
from .. import repositorio as repo
from ..modelos import Cliente, Documento, TIPOS_DOCUMENTO
from ..seguridad import cualquiera, solo_admin

router = APIRouter()
log = logging.getLogger(__name__)


def nombre_seguro(nombre: str | None) -> str:
    """Nombre de archivo sin rutas ni caracteres de control, máximo 200 caracteres."""
    base = PurePath((nombre or "archivo").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f/]", "", base).strip(" .")
    return (base or "archivo")[:200]


def carpeta_destino(db, rec, registro, tipo: str) -> str:
    if rec.entidad in ("compra", "proveedor"):
        return drive.carpeta(drive.CARPETA_COMPRAS)
    if tipo in drive.CARPETA_POR_TIPO:
        return drive.carpeta(drive.CARPETA_POR_TIPO[tipo])
    cliente = registro if rec.entidad == "cliente" else db.get(Cliente, getattr(registro, "cliente_id", 0) or 0)
    if cliente is None:
        return drive.carpeta("Otros")
    if not cliente.drive_folder_id:  # Clientes/00001 - Nombre (se crea sola)
        clientes = drive.carpeta(drive.CARPETA_CLIENTES)
        cliente.drive_folder_id = drive.carpeta(f"{cliente.id:05d} - {nombre_seguro(cliente.nombre)}", clientes)
        db.commit()
    return cliente.drive_folder_id


def _volver(rec, registro_id: int, msg: str) -> RedirectResponse:
    return RedirectResponse(f"/admin/{rec.nombre}/{registro_id}?msg={msg}#archivos", status_code=303)


@router.post("/{recurso}/{registro_id}/archivos")
def subir_archivo(recurso: str, registro_id: int, tipo: str = Form(...),
                  descripcion: str = Form("", max_length=255), archivo: UploadFile = File(...),
                  sesion=Depends(cualquiera), db=Depends(get_db)):
    rec = repo.recurso_o_404(recurso)
    if not rec.entidad or tipo not in TIPOS_DOCUMENTO:
        raise HTTPException(400, "Esta sección no admite archivos de ese tipo")
    registro = repo.obtener_o_404(db, rec, registro_id)
    cabecera = archivo.file.read(8)
    archivo.file.seek(0)
    try:
        drive.validar(cabecera, archivo.content_type or "", archivo.size or 0)
        destino = carpeta_destino(db, rec, registro, tipo)
        subido = drive.subir(archivo.file, nombre_seguro(archivo.filename), archivo.content_type, destino)
    except drive.ArchivoNoValido as error:
        return _volver(rec, registro_id, error.codigo)
    except drive.DriveNoConfigurado:
        return _volver(rec, registro_id, "drive_no_configurado")
    except Exception:  # errores de red o de la API de Google
        log.exception("Error subiendo a Drive")
        return _volver(rec, registro_id, "drive_error")
    db.add(Documento(entidad=rec.entidad, entidad_id=registro_id, tipo=tipo, nombre=subido["name"],
                     mime_type=subido["mimeType"], tamano_bytes=int(subido.get("size") or 0),
                     drive_file_id=subido["id"], drive_web_link=subido.get("webViewLink"),
                     descripcion=descripcion.strip() or None, subido_por=sesion.usuario.id))
    db.commit()
    return _volver(rec, registro_id, "subido")


@router.get("/archivos/{documento_id}")
def abrir_archivo(documento_id: int, sesion=Depends(cualquiera), db=Depends(get_db)):
    doc = db.get(Documento, documento_id)
    if doc is None:
        raise HTTPException(404, "Archivo no encontrado")
    try:
        meta, contenido = drive.descargar(doc.drive_file_id)
    except drive.DriveNoConfigurado as error:
        raise HTTPException(503, str(error)) from error
    except Exception as error:
        log.exception("Error descargando de Drive")
        raise HTTPException(502, "Google Drive no respondió") from error
    mime = meta.get("mimeType") or doc.mime_type
    disposicion = "inline" if mime in drive.MIME_PERMITIDOS else "attachment"
    return Response(contenido, media_type=mime, headers={
        "Content-Disposition": f"{disposicion}; filename*=UTF-8''{quote(meta.get('name') or doc.nombre)}",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/archivos/{documento_id}/borrar")
def desvincular_archivo(documento_id: int, sesion=Depends(solo_admin), db=Depends(get_db)):
    doc = db.get(Documento, documento_id)
    if doc is None:
        raise HTTPException(404, "Archivo no encontrado")
    rec, _ = repo.registro_de_entidad(db, doc.entidad, doc.entidad_id)
    try:
        drive.a_papelera(doc.drive_file_id)
    except drive.DriveNoConfigurado:
        return _volver(rec, doc.entidad_id, "drive_no_configurado")
    except Exception as error:
        if getattr(getattr(error, "resp", None), "status", None) != 404:  # ya no existía en Drive
            log.exception("Error enviando a la papelera de Drive")
            return _volver(rec, doc.entidad_id, "drive_error")
    db.delete(doc)
    db.commit()
    return _volver(rec, doc.entidad_id, "desvinculado")
