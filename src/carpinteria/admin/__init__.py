"""Panel /admin: login con roles, CRUD de la base MariaDB y archivos en Google Drive.

Solo este paquete usa la base de datos; la web pública no lo necesita para funcionar.
"""

from pathlib import Path

from fastapi import APIRouter

RUTA_ESTATICOS = Path(__file__).resolve().parent / "static"

router = APIRouter(prefix="/admin", include_in_schema=False)

# El orden importa: las rutas fijas (/login, /usuarios, /conocimiento, /cotizador, /archivos, /exportar) van antes que
# las genéricas /{recurso}/... del CRUD.
from .rutas import auth, conocimiento, cotizador, crud, documentos, exportar, panel, usuarios  # noqa: E402

# /admin (ruta vacía) no se puede incluir desde un sub-router sin prefijo: se añade aquí.
router.add_api_route("", panel.panel, methods=["GET"])
for _modulo in (auth, usuarios, conocimiento, cotizador, documentos, exportar, crud):
    router.include_router(_modulo.router)

from .cabeceras import cabeceras_admin  # noqa: E402

__all__ = ["router", "RUTA_ESTATICOS", "cabeceras_admin"]
