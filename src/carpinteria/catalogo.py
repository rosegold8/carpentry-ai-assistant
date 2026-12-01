"""Carga del catálogo del negocio (materiales, productos y políticas)."""

import copy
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


# Campos con dinero que nunca salen hacia la web pública ni hacia el chat:
# los precios solo los pone el taller en el panel (revisión humana).
CAMPOS_PRIVADOS = {"precio_m2", "mano_de_obra", "factor_material"}


def catalogo_publico() -> dict:
    """Catálogo sin precios ni costes: lo que puede ver cualquiera."""
    datos = copy.deepcopy(cargar_catalogo())
    for seccion in ("materiales", "productos"):
        for item in datos.get(seccion, {}).values():
            for campo in CAMPOS_PRIVADOS:
                item.pop(campo, None)
    return datos


def catalogo_publico_como_texto() -> str:
    return json.dumps(catalogo_publico(), ensure_ascii=False, indent=2)
