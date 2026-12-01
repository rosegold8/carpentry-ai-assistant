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
from .embedder import palabras

# Palabras que no dicen de qué trata una pregunta: no cuentan en la coincidencia léxica.
_VACIAS = frozenset(
    "que como para por con sin una uno unos unas los las del son hay mas muy cual cuales cuando donde quien "
    "puedo puede pueden hacen hace tienen tiene esta este esto estos estas sobre entre desde hasta ese esa eso".split())


def a_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def a_vector(datos: bytes) -> np.ndarray:
    return np.frombuffer(datos, dtype=np.float32)


@dataclass
class Resultado:
    """Un fragmento recuperado, con su origen y lo parecido que es a la consulta."""

    fuente: str
    titulo: str
    seccion: str
    texto: str
    puntuacion: float  # por la que se ordena: similitud + refuerzo léxico
    similitud: float   # coseno entre los vectores (0 a 1): la que se compara con el umbral


def raices(texto: str) -> set[str]:
    """Raíces aproximadas de las palabras con contenido ('barnices' y 'barnizado' → 'barni')."""
    return {p[:5] for p in palabras(texto) if len(p) > 2 and p not in _VACIAS}


def buscar_similares(db, vector: np.ndarray, modelo: str, k: int, umbral: float = 0.0,
                     consulta: str = "", peso_lexico: float = 0.0) -> list[Resultado]:
    """Los k fragmentos más parecidos a `vector`, de mayor a menor, que superan el umbral.

    Solo compara con fragmentos indexados con el mismo modelo: vectores de modelos
    distintos no son comparables (ni siquiera tienen el mismo tamaño).

    Búsqueda híbrida: si se pasa la consulta y un peso, al coseno se le suma la
    fracción de palabras de la consulta que aparecen en el fragmento. Ayuda con
    términos exactos («MDF», «polilla») que un modelo pequeño difumina. El umbral
    se sigue aplicando solo al coseno: el refuerzo ordena, no hace pasar a nadie.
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
    puntos = similitudes
    buscadas = raices(consulta) if peso_lexico else set()
    if buscadas:
        coincidencia = np.array([len(buscadas & raices(f"{f.titulo} {f.seccion} {f.texto}")) / len(buscadas)
                                 for f in filas], dtype=np.float32)
        puntos = similitudes + peso_lexico * coincidencia
    mejores = [i for i in np.argsort(-puntos, kind="stable") if similitudes[i] >= umbral][:k]
    return [
        Resultado(fuente=filas[i].ruta, titulo=filas[i].titulo, seccion=filas[i].seccion, texto=filas[i].texto,
                  puntuacion=round(float(puntos[i]), 4), similitud=round(float(similitudes[i]), 4))
        for i in mejores
    ]
