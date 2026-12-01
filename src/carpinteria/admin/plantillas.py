"""Jinja2: render de páginas del panel y formato de valores."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Request
from fastapi.templating import Jinja2Templates

from .recursos import RECURSOS, menu

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")

MENSAJES = {
    "creado": "Registro creado.",
    "guardado": "Cambios guardados.",
    "borrado": "Registro borrado.",
    "enviado": "Presupuesto marcado como enviado.",
    "subido": "Archivo subido a Google Drive.",
    "desvinculado": "Archivo enviado a la papelera de Drive y desvinculado.",
    "tipo_no_valido": "Tipo de archivo no permitido (PDF, JPG, PNG o WEBP).",
    "muy_grande": "El archivo es demasiado grande.",
    "vacio": "El archivo está vacío.",
    "drive_no_configurado": "Google Drive no está configurado en el servidor.",
    "drive_error": "Google Drive no respondió. Inténtalo de nuevo.",
    "conocimiento_subido": "Documento subido e indexado en la base de conocimiento.",
    "conocimiento_borrado": "Documento borrado de la base de conocimiento.",
    "conocimiento_reindexado": "Base de conocimiento reindexada.",
    "conocimiento_tipo": "Tipo de documento no permitido (solo .md, .txt o .pdf).",
    "conocimiento_error": "No se pudo indexar algún documento. Revisa los logs del servidor.",
}
ERRORES = {"tipo_no_valido", "muy_grande", "vacio", "drive_no_configurado", "drive_error",
           "conocimiento_tipo", "conocimiento_error"}


def numero(valor) -> str:
    """1234.5 → 1.234,50"""
    if valor is None:
        return ""
    texto = f"{Decimal(valor):,.2f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def fecha(valor) -> str:
    if isinstance(valor, datetime):
        return valor.astimezone().strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return ""


def mostrar(registro, campo, refs: dict | None = None) -> str:
    valor = getattr(registro, campo.nombre)
    if valor is None:
        return ""
    if campo.tipo == "ref":
        return (refs or {}).get(campo.nombre, {}).get(valor, f"#{valor}")
    if campo.tipo == "booleano":
        return "Sí" if valor else "No"
    if campo.tipo == "decimal":
        return numero(valor)
    if campo.tipo == "fecha":
        return fecha(valor)
    if campo.tipo == "opciones":
        return str(valor).replace("_", " ").capitalize()
    return str(valor)


def url_con(request: Request, **cambios) -> str:
    """URL actual con algunos parámetros cambiados (paginación, orden)."""
    params = dict(request.query_params)
    params.pop("msg", None)
    for clave, valor in cambios.items():
        if valor in (None, ""):
            params.pop(clave, None)
        else:
            params[clave] = valor
    return request.url.path + ("?" + urlencode(params) if params else "")


def tamano(bytes_: int | None) -> str:
    if not bytes_:
        return ""
    for unidad in ("B", "KB", "MB", "GB"):
        if bytes_ < 1024:
            return f"{bytes_:.0f} {unidad}"
        bytes_ /= 1024
    return f"{bytes_:.1f} TB"


templates.env.filters.update(numero=numero, fecha=fecha, tamano=tamano)
templates.env.globals.update(mostrar=mostrar, url_con=url_con, RECURSOS=RECURSOS)


def render(request: Request, nombre: str, sesion=None, status_code: int = 200, **contexto):
    msg = request.query_params.get("msg", "")
    contexto.update(
        usuario=sesion.usuario if sesion else None,
        csrf=sesion.csrf_token if sesion else "",
        menu=menu(),
        ruta=request.url.path,
        aviso=MENSAJES.get(msg, ""),
        aviso_error=msg in ERRORES,
    )
    return templates.TemplateResponse(request, nombre, contexto, status_code=status_code)
