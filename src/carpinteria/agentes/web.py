"""Vista web sencilla de los logs .md: /agentes/logs y /agentes/logs/<trabajo>.

Desactivada por defecto. Solo responde si AGENTES_LOGS_WEB=true y la petición
llega desde la propia máquina (127.0.0.1 / ::1): los logs son internos.
"""

import html
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from .configuracion import cargar_configuracion
from .registro import actualizar_indice, buscar_conversacion

router = APIRouter(prefix="/agentes", include_in_schema=False)

_ESTILO = ("body{margin:0;background:#0c0c0b;color:#eceae4;font:15px/1.6 Poppins,system-ui,sans-serif}"
           "main{max-width:900px;margin:0 auto;padding:40px 20px}pre{white-space:pre-wrap;word-wrap:break-word;"
           "font:13px/1.6 ui-monospace,Consolas,monospace}a{color:#c8914f}")


def _permitido(request: Request) -> None:
    activo = os.getenv("AGENTES_LOGS_WEB", "false").strip().lower() in ("1", "true", "si", "sí", "yes")
    local = request.client is not None and request.client.host in ("127.0.0.1", "::1", "localhost", "testclient")
    if not (activo and local):
        raise HTTPException(status_code=404)


def _pagina(titulo: str, cuerpo: str) -> HTMLResponse:
    return HTMLResponse(
        f'<!doctype html><html lang="es"><meta charset="utf-8"><meta name="robots" content="noindex">'
        f"<meta name=viewport content='width=device-width,initial-scale=1'><title>{html.escape(titulo)}</title>"
        f"<style>{_ESTILO}</style><main>{cuerpo}</main></html>",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/logs")
def indice(request: Request) -> HTMLResponse:
    _permitido(request)
    config = cargar_configuracion()
    filas = []
    for ruta in sorted((config.logs_dir / "conversaciones").glob("*.md"), reverse=True):
        trabajo = ruta.stem.split("_", 1)[-1]
        filas.append(f'<li><a href="/agentes/logs/{html.escape(trabajo)}">{html.escape(ruta.stem)}</a></li>')
    actualizar_indice(config.logs_dir)
    return _pagina("Conversaciones", "<h1>Conversaciones de los agentes</h1><ul>" + "".join(filas) + "</ul>")


@router.get("/logs/{trabajo}")
def ver(trabajo: str, request: Request) -> HTMLResponse:
    _permitido(request)
    if not trabajo.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400)
    ruta = buscar_conversacion(cargar_configuracion().logs_dir, trabajo)
    if not ruta:
        raise HTTPException(status_code=404)
    texto = ruta.read_text(encoding="utf-8")
    return _pagina(ruta.stem, f'<p><a href="/agentes/logs">← Todas</a></p><pre>{html.escape(texto)}</pre>')
