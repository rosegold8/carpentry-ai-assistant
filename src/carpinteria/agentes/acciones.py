"""Ejecución de acciones externas ya confirmadas.

Hoy todas son SIMULADAS: se guardan en AGENTES_DATOS_DIR/bandeja_salida/<tipo>/
para revisarlas, y nada sale realmente del taller.
TODO: conectar SMTP (enviar_email), API del proveedor (hacer_pedido),
redes sociales (publicar), Google Ads / Meta (gastar_anuncios) y el programa
de facturación (emitir_factura). Cada integración debe seguir recibiendo solo
acciones confirmadas por el orquestador.
"""

import json

from .base import Contexto
from .schemas import AccionExterna, UsoHerramienta


def ejecutar_accion(accion: AccionExterna, trabajo_id: str, contexto: Contexto) -> UsoHerramienta:
    carpeta = contexto.config.bandeja_salida / accion.tipo
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"{trabajo_id}_{contexto.reloj():%H%M%S}_{accion.agente}.json"
    (carpeta / nombre).write_text(
        json.dumps({"trabajo_id": trabajo_id, **accion.model_dump()}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return UsoHerramienta(nombre=accion.tipo, resultado=f"SIMULADO: guardado en bandeja_salida/{accion.tipo}/{nombre}")
