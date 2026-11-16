"""Confirmación humana de acciones externas.

Un confirmador es cualquier función `(SolicitudConfirmacion) -> bool`. Por defecto
el orquestador usa `denegar_todo`: sin un "sí" explícito no sale nada del taller.
"""

import json
from typing import Callable

from .privacidad import enmascarar_datos
from .schemas import NOMBRES, SolicitudConfirmacion

Confirmador = Callable[[SolicitudConfirmacion], bool]


def describir(solicitud: SolicitudConfirmacion, ocultar: bool = False) -> str:
    """Texto que ve el usuario: qué se hará, a quién y con qué datos."""
    a = solicitud.accion
    datos = enmascarar_datos(a.datos) if ocultar else a.datos
    destinatario = enmascarar_datos(a.destinatario) if ocultar else a.destinatario
    return (
        f"Acción: {a.tipo} (pide {NOMBRES.get(a.agente, a.agente)})\n"
        f"Qué se hará: {a.descripcion}\n"
        f"A quién: {destinatario}\n"
        f"Con qué datos: {json.dumps(datos, ensure_ascii=False)}"
    )


def denegar_todo(_: SolicitudConfirmacion) -> bool:
    return False


class ConfirmadorConsola:
    """Pregunta en la terminal y espera "s"."""

    def __call__(self, solicitud: SolicitudConfirmacion) -> bool:
        print("\n--- Confirmación requerida ---")
        print(describir(solicitud))
        return input("¿Confirmas? [s/N]: ").strip().lower() in ("s", "si", "sí", "y", "yes")


class ConfirmadorGuion:
    """Respuestas preparadas (pruebas y simulaciones). Guarda lo que se le preguntó."""

    def __init__(self, respuestas: dict[str, bool] | bool = False):
        self.respuestas = respuestas
        self.preguntas: list[SolicitudConfirmacion] = []

    def __call__(self, solicitud: SolicitudConfirmacion) -> bool:
        self.preguntas.append(solicitud)
        if isinstance(self.respuestas, bool):
            return self.respuestas
        return self.respuestas.get(solicitud.accion.tipo, False)
