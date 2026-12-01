"""Embeddings: convierten un texto en un vector para comparar significados.

Groq no ofrece embeddings, así que se calculan en local con fastembed (ONNX, sin
PyTorch). Todo el RAG depende solo de la interfaz `Embedder`, de modo que el
modelo se puede cambiar sin tocar el resto.
"""

import hashlib
import re
import unicodedata
from functools import lru_cache
from typing import Protocol

import numpy as np

from .. import config


class Embedder(Protocol):
    """Lo que necesita el RAG de un modelo de embeddings."""

    nombre: str  # identifica el modelo: si cambia, hay que reindexar

    def embed(self, textos: list[str]) -> np.ndarray:
        """Matriz float32 de forma (len(textos), dim) con vectores de norma 1."""
        ...


def normalizar(matriz: np.ndarray) -> np.ndarray:
    """Deja cada fila con norma 1: así el producto escalar es la similitud coseno."""
    matriz = np.asarray(matriz, dtype=np.float32)
    normas = np.linalg.norm(matriz, axis=1, keepdims=True)
    return matriz / np.where(normas == 0, 1, normas)


class FastEmbedEmbedder:
    """Modelo real. fastembed se importa al primer uso: ni los tests ni el arranque lo cargan."""

    def __init__(self, modelo: str | None = None, cache: str | None = None):
        self.nombre = modelo or config.RAG_EMBEDDING_MODEL
        self._cache = cache or config.RAG_MODEL_CACHE or None
        self._modelo = None

    def embed(self, textos: list[str]) -> np.ndarray:
        if self._modelo is None:
            from fastembed import TextEmbedding

            self._modelo = TextEmbedding(model_name=self.nombre, cache_dir=self._cache)
        return normalizar(np.array(list(self._modelo.embed(textos))))


def palabras(texto: str) -> list[str]:
    """Palabras en minúsculas y sin acentos ('Garantía' y 'garantia' cuentan igual)."""
    sin_acentos = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", sin_acentos)


class FakeEmbedder:
    """Embedder determinista para pruebas: cada palabra suma 1 en una posición fija del vector.

    No entiende significados, solo palabras compartidas, pero no descarga nada y
    siempre devuelve lo mismo, que es lo que necesitan los tests y el CI.
    """

    nombre = "fake"

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, textos: list[str]) -> np.ndarray:
        matriz = np.zeros((len(textos), self.dim), dtype=np.float32)
        for fila, texto in enumerate(textos):
            for palabra in palabras(texto):
                if len(palabra) > 2:  # artículos y preposiciones cortas solo meten ruido
                    posicion = int.from_bytes(hashlib.md5(palabra.encode()).digest()[:4], "big") % self.dim
                    matriz[fila, posicion] += 1
        return normalizar(matriz)


@lru_cache
def obtener_embedder() -> Embedder:
    """Embedder configurado en RAG_EMBEDDING_MODEL (se crea una sola vez)."""
    if config.RAG_EMBEDDING_MODEL == "fake":
        return FakeEmbedder()
    return FastEmbedEmbedder()
