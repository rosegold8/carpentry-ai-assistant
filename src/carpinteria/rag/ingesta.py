"""Ingesta: lee data/knowledge, trocea cada documento y guarda sus vectores en la BD.

El reindexado es incremental: un archivo solo se reprocesa si cambió su
contenido (hash SHA-256) o el modelo de embeddings, y los documentos cuyo
archivo ya no existe se borran del índice.
"""

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select

from .. import config
from ..admin.modelos import ChunkConocimiento, DocumentoConocimiento, ahora
from . import almacen
from . import embedder as embeddings
from .chunking import trocear
from .embedder import Embedder

log = logging.getLogger(__name__)

RAIZ_REPO = Path(__file__).resolve().parents[3]
EXTENSIONES = (".md", ".txt", ".pdf")


@dataclass
class Resumen:
    """Qué hizo un reindexado."""

    nuevos: list[str] = field(default_factory=list)
    actualizados: list[str] = field(default_factory=list)
    sin_cambios: list[str] = field(default_factory=list)
    eliminados: list[str] = field(default_factory=list)
    errores: dict[str, str] = field(default_factory=dict)
    vectores_calculados: int = 0  # fragmentos que hubo que pasar por el modelo


def carpeta_conocimiento() -> Path:
    ruta = Path(config.RAG_KNOWLEDGE_DIR)
    return ruta if ruta.is_absolute() else RAIZ_REPO / ruta


def archivos(carpeta: Path) -> list[Path]:
    """Documentos indexables de la carpeta (sin subcarpetas ni archivos ocultos)."""
    if not carpeta.is_dir():
        return []
    return sorted(a for a in carpeta.iterdir()
                  if a.is_file() and a.suffix.lower() in EXTENSIONES and not a.name.startswith("."))


def extraer_texto(nombre: str, contenido: bytes) -> str:
    if nombre.lower().endswith(".pdf"):
        from io import BytesIO

        from pypdf import PdfReader  # solo se carga si hay algún PDF

        return "\n\n".join(pagina.extract_text() or "" for pagina in PdfReader(BytesIO(contenido)).pages)
    return contenido.decode("utf-8-sig", errors="replace")


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _indexar(db, embedder: Embedder, doc: DocumentoConocimiento, contenido: bytes) -> int:
    """Sustituye los fragmentos de `doc` por los del contenido nuevo. Devuelve los vectores calculados."""
    titulo, fragmentos = trocear(extraer_texto(doc.ruta, contenido), doc.ruta)
    # Lo que se vectoriza lleva título y sección: "Exterior" a secas no dice de qué habla el fragmento.
    a_vectorizar = [f"{titulo}\n{f.seccion}\n{f.texto}" for f in fragmentos]
    hashes = [_sha(t.encode()) for t in a_vectorizar]

    # Los fragmentos que no cambiaron conservan su vector (si son del mismo modelo).
    conocidos: dict[str, bytes] = {}
    if doc.id is not None and doc.modelo == embedder.nombre:
        conocidos = dict(db.execute(select(ChunkConocimiento.hash_contenido, ChunkConocimiento.embedding)
                                    .where(ChunkConocimiento.documento_id == doc.id)).all())
    pendientes = [i for i, h in enumerate(hashes) if h not in conocidos]
    if pendientes:
        vectores = embedder.embed([a_vectorizar[i] for i in pendientes])
        conocidos.update({hashes[i]: almacen.a_bytes(v) for i, v in zip(pendientes, vectores)})

    if doc.id is not None:
        db.execute(delete(ChunkConocimiento).where(ChunkConocimiento.documento_id == doc.id))
    doc.titulo, doc.hash_contenido, doc.modelo = titulo[:255], _sha(contenido), embedder.nombre
    doc.num_chunks, doc.tamano_bytes, doc.indexado_en = len(fragmentos), len(contenido), ahora()
    db.add(doc)
    db.flush()  # un documento nuevo necesita su id antes de guardar los fragmentos
    db.add_all(ChunkConocimiento(documento_id=doc.id, orden=orden, seccion=f.seccion[:255], texto=f.texto,
                                 hash_contenido=h, embedding=conocidos[h])
               for orden, (f, h) in enumerate(zip(fragmentos, hashes)))
    return len(pendientes)


def reindexar(db, embedder: Embedder | None = None, carpeta: Path | None = None) -> Resumen:
    """Pone el índice al día con la carpeta de conocimiento."""
    embedder = embedder or embeddings.obtener_embedder()
    carpeta = carpeta or carpeta_conocimiento()
    resumen = Resumen()
    indexados = {d.ruta: d for d in db.scalars(select(DocumentoConocimiento))}
    presentes = set()

    for archivo in archivos(carpeta):
        presentes.add(archivo.name)
        doc = indexados.get(archivo.name)
        try:
            contenido = archivo.read_bytes()
            if doc and doc.hash_contenido == _sha(contenido) and doc.modelo == embedder.nombre:
                resumen.sin_cambios.append(archivo.name)
                continue
            # Punto de guardado: si este archivo falla, no arrastra a los demás.
            with db.begin_nested():
                resumen.vectores_calculados += _indexar(
                    db, embedder, doc or DocumentoConocimiento(ruta=archivo.name, modelo=""), contenido)
            (resumen.actualizados if doc else resumen.nuevos).append(archivo.name)
        except Exception as error:  # PDF dañado, archivo ilegible...: se anota y se sigue con el resto
            log.exception("No se pudo indexar %s", archivo.name)
            resumen.errores[archivo.name] = str(error) or type(error).__name__

    for ruta, doc in indexados.items():
        if ruta not in presentes:
            db.execute(delete(ChunkConocimiento).where(ChunkConocimiento.documento_id == doc.id))
            db.delete(doc)
            resumen.eliminados.append(ruta)
    db.commit()
    return resumen
