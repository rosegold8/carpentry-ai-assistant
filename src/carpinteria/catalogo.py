"""Carga del catálogo ficticio del negocio (materiales, productos y políticas)."""

import json
from functools import lru_cache
from pathlib import Path

# Ruta al archivo data/catalogo.json, relativa a la raíz del repositorio.
RUTA_CATALOGO = Path(__file__).resolve().parents[2] / "data" / "catalogo.json"


@lru_cache
def cargar_catalogo(ruta: Path = RUTA_CATALOGO) -> dict:
    """Lee el catálogo una sola vez y lo guarda en memoria (caché)."""
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def catalogo_como_texto() -> str:
    """Devuelve el catálogo en formato JSON legible para dárselo al modelo como contexto."""
    return json.dumps(cargar_catalogo(), ensure_ascii=False, indent=2)
