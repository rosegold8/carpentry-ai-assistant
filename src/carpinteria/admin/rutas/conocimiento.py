"""/admin/conocimiento: documentos de la base de conocimiento del asistente (RAG).

Listar, subir, borrar y reindexar los documentos de data/knowledge, y probar qué
fragmentos devuelve una consulta. Mismas reglas que el resto del panel: sesión,
CSRF en los POST y solo un admin puede borrar.
"""

import logging

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from ... import config
from ...db import get_db
# Se importan los módulos (no sus funciones): rag y admin se importan entre sí.
from ...rag import almacen, busqueda, ingesta
from ...rag import embedder as embeddings
from ..modelos import ChunkConocimiento, ConsultaConocimiento, DocumentoConocimiento
from ..plantillas import render
from ..seguridad import cualquiera, solo_admin
from .documentos import nombre_seguro

router = APIRouter()
log = logging.getLogger(__name__)


def _volver(msg: str) -> RedirectResponse:
    return RedirectResponse(f"/admin/conocimiento?msg={msg}", status_code=303)


def _reindexar(db, msg_ok: str) -> RedirectResponse:
    try:
        resumen = ingesta.reindexar(db)
    except Exception:  # p. ej. no se pudo cargar el modelo de embeddings
        log.exception("Error reindexando la base de conocimiento")
        db.rollback()
        return _volver("conocimiento_error")
    return _volver("conocimiento_error" if resumen.errores else msg_ok)


def _probar(db, consulta: str) -> list[dict]:
    """Fragmentos más parecidos a la consulta, también los que no llegan al umbral (no se registra)."""
    embedder = embeddings.obtener_embedder()
    vector = embedder.embed([consulta])[0]
    return [{"r": r, "relevante": r.similitud >= config.RAG_MIN_SIMILITUD}
            for r in almacen.buscar_similares(db, vector, embedder.nombre, busqueda.K_MAXIMO,
                                              consulta=consulta, peso_lexico=config.RAG_PESO_LEXICO)]


@router.get("/conocimiento")
def conocimiento(request: Request, q: str = Query("", max_length=300),
                 sesion=Depends(cualquiera), db=Depends(get_db)):
    documentos = db.scalars(select(DocumentoConocimiento).order_by(DocumentoConocimiento.ruta)).all()
    indexados = {d.ruta for d in documentos}
    sin_indexar = [a.name for a in ingesta.archivos(ingesta.carpeta_conocimiento()) if a.name not in indexados]
    q, prueba, error = q.strip(), None, ""
    if len(q) >= 3:
        try:
            prueba = _probar(db, q)
        except Exception:
            log.exception("Error probando una consulta en la base de conocimiento")
            error = "No se pudo cargar el modelo de embeddings. Revisa RAG_EMBEDDING_MODEL y los logs."
    sin_respuesta = db.scalars(select(ConsultaConocimiento).where(ConsultaConocimiento.resultados == 0)
                               .order_by(ConsultaConocimiento.id.desc()).limit(8)).all()
    return render(request, "conocimiento.html", sesion, documentos=documentos, sin_indexar=sin_indexar,
                  fragmentos=db.scalar(select(func.count()).select_from(ChunkConocimiento)),
                  uso=busqueda.estadisticas(db), sin_respuesta=sin_respuesta, q=q, prueba=prueba, error=error,
                  modelo=config.RAG_EMBEDDING_MODEL, umbral=config.RAG_MIN_SIMILITUD, top_k=config.RAG_TOP_K,
                  extensiones=", ".join(ingesta.EXTENSIONES), max_mb=config.RAG_MAX_MB)


@router.post("/conocimiento/subir")
def subir(archivo: UploadFile = File(...), sesion=Depends(cualquiera), db=Depends(get_db)):
    nombre = nombre_seguro(archivo.filename).lstrip(".")
    if not nombre.lower().endswith(ingesta.EXTENSIONES):
        return _volver("conocimiento_tipo")
    contenido = archivo.file.read(config.RAG_MAX_MB * 1024 * 1024 + 1)
    if len(contenido) > config.RAG_MAX_MB * 1024 * 1024:
        return _volver("muy_grande")
    if not contenido.strip():
        return _volver("vacio")
    if nombre.lower().endswith(".pdf") and not contenido.startswith(b"%PDF-"):
        return _volver("conocimiento_tipo")
    carpeta = ingesta.carpeta_conocimiento()
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_bytes(contenido)  # mismo nombre = se sustituye el documento
    return _reindexar(db, "conocimiento_subido")


@router.post("/conocimiento/reindexar")
def reindexar(sesion=Depends(cualquiera), db=Depends(get_db)):
    return _reindexar(db, "conocimiento_reindexado")


@router.post("/conocimiento/borrar")
def borrar(nombre: str = Form(...), sesion=Depends(solo_admin), db=Depends(get_db)):
    carpeta = ingesta.carpeta_conocimiento()
    # Solo se borra un archivo que esté en la lista de la carpeta: nunca una ruta que venga del formulario.
    archivo = next((a for a in ingesta.archivos(carpeta) if a.name == nombre), None)
    if archivo is not None:
        archivo.unlink()
    return _reindexar(db, "conocimiento_borrado")  # también limpia un documento cuyo archivo ya no existía
