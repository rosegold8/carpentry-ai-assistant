"""Utilidades compartidas por las pruebas: un cliente de Anthropic falso."""

from types import SimpleNamespace

import pytest


def bloque_texto(texto):
    return SimpleNamespace(type="text", text=texto)


def bloque_herramienta(nombre, argumentos, id_="toolu_1"):
    return SimpleNamespace(type="tool_use", name=nombre, input=argumentos, id=id_)


def respuesta(*bloques, stop_reason="end_turn"):
    return SimpleNamespace(content=list(bloques), stop_reason=stop_reason)


class ClienteFalso:
    """Imita `Anthropic().messages.create` devolviendo respuestas preparadas en orden."""

    def __init__(self, respuestas):
        self._respuestas = list(respuestas)
        self.llamadas = []
        self.messages = self  # para poder usar cliente.messages.create(...)

    def create(self, **kwargs):
        self.llamadas.append(kwargs)
        return self._respuestas.pop(0)


@pytest.fixture
def cliente_falso():
    return ClienteFalso
