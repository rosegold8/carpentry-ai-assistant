"""Utilidades compartidas por las pruebas: un cliente falso compatible con OpenAI."""

import json
from types import SimpleNamespace

import pytest


def llamada_herramienta(nombre, argumentos, id_="call_1"):
    funcion = SimpleNamespace(name=nombre, arguments=json.dumps(argumentos))
    return SimpleNamespace(id=id_, type="function", function=funcion)


def respuesta(texto=None, *llamadas):
    mensaje = SimpleNamespace(content=texto, tool_calls=list(llamadas) or None)
    return SimpleNamespace(choices=[SimpleNamespace(message=mensaje)])


class ClienteFalso:
    """Imita `OpenAI().chat.completions.create` devolviendo respuestas preparadas en orden."""

    def __init__(self, respuestas):
        self._respuestas = list(respuestas)
        self.llamadas = []
        # para poder usar cliente.chat.completions.create(...)
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.llamadas.append(kwargs)
        return self._respuestas.pop(0)


@pytest.fixture
def cliente_falso():
    return ClienteFalso
