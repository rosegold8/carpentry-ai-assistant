"""Almacén vectorial sobre la misma base de datos del panel (MariaDB).

Cada vector se guarda como BLOB (float32) junto a su fragmento y la búsqueda se
hace en memoria con numpy. Con el volumen de una carpintería (decenas de
documentos, unos cientos de fragmentos) es instantáneo y evita depender de una
extensión vectorial o de otro servicio.
"""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import select

from ..admin.modelos import ChunkConocimiento, DocumentoConocimiento


def a_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def a_vector(datos: bytes) -> np.ndarray:
    return np.frombuffer(datos, dtype=np.float32)


@dataclass
class Resultado:
    """Un fragmento recuperado, con su origen y su similitud con la consulta (0 a 1)."""

    fuente: str
    titulo: str
    seccion: str
    texto: str
    puntuacion: float


def buscar_similares(db, vector: np.ndarray, modelo: str, k: int, umbral: float = 0.0) -> list[Resultado]:
    """Los k fragmentos más parecidos a `vector`, de mayor a menor, que superan el umbral.

    Solo compara con fragmentos indexados con el mismo modelo: vectores de modelos
    distintos no son comparables (ni siquiera tienen el mismo tamaño).
    """
    filas = db.execute(
        select(ChunkConocimiento.embedding, ChunkConocimiento.texto, ChunkConocimiento.seccion,
               DocumentoConocimiento.ruta, DocumentoConocimiento.titulo)
        .join(DocumentoConocimiento, ChunkConocimiento.documento_id == DocumentoConocimiento.id)
        .where(DocumentoConocimiento.modelo == modelo)
        .order_by(ChunkConocimiento.id)
    ).all()
    if not filas or k < 1:
        return []
    matriz = np.vstack([a_vector(f.embedding) for f in filas])
    similitudes = matriz @ np.asarray(vector, dtype=np.float32)  # vectores de norma 1: esto es el coseno
    mejores = np.argsort(-similitudes, kind="stable")[:k]
    return [
        Resultado(fuente=filas[i].ruta, titulo=filas[i].titulo, seccion=filas[i].seccion,
                  texto=filas[i].texto, puntuacion=round(float(similitudes[i]), 4))
        for i in mejores if similitudes[i] >= umbral
    ]
