"""Descargas a Excel: /admin/exportar/excel (todo) y /admin/{recurso}/exportar (una lista)."""

from datetime import date

from fastapi import Depends, HTTPException, Request
from fastapi import APIRouter
from fastapi.responses import Response

from ...db import get_db
from .. import exportar
from .. import repositorio as repo
from ..seguridad import cualquiera, solo_admin

router = APIRouter()

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _descarga(contenido: bytes, tipo: str, nombre: str) -> Response:
    return Response(contenido, media_type=tipo, headers={
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "Cache-Control": "no-store",
    })


@router.get("/exportar/excel")
def libro_completo(sesion=Depends(solo_admin), db=Depends(get_db)):
    """Toda la base en un .xlsx (una hoja por tabla). Solo admin: incluye todos los datos."""
    return _descarga(exportar.libro_completo(db), XLSX, f"decojerry_{date.today():%Y-%m-%d}.xlsx")


@router.get("/{recurso}/exportar")
def lista(request: Request, recurso: str, formato: str = "xlsx", q: str = "", orden: str = "",
          sesion=Depends(cualquiera), db=Depends(get_db)):
    """La lista que se ve en pantalla, con su búsqueda y filtros, sin paginar."""
    rec = repo.recurso_o_404(recurso)
    filtros = {f: request.query_params.get(f, "") for f in rec.filtros}
    nombre = f"{rec.nombre}_{date.today():%Y-%m-%d}"
    if formato == "csv":
        return _descarga(exportar.lista_csv(db, rec, q, filtros, orden), "text/csv; charset=utf-8",
                         f"{nombre}.csv")
    if formato == "xlsx":
        return _descarga(exportar.lista_xlsx(db, rec, q, filtros, orden), XLSX, f"{nombre}.xlsx")
    raise HTTPException(400, "Formato no válido: usa xlsx o csv")
