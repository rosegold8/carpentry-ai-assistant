"""Núcleo de IA: conversa con Claude usando el catálogo como contexto y herramientas."""

import json

from anthropic import Anthropic

from . import config
from .catalogo import catalogo_como_texto
from .herramientas import HERRAMIENTAS, ejecutar_herramienta

# Límite de vueltas en el ciclo de herramientas, para evitar ciclos infinitos.
MAX_VUELTAS = 5


def construir_instrucciones() -> str:
    """Prompt de sistema: le dice al modelo quién es, qué sabe y cómo debe responder."""
    return (
        "Eres el asistente virtual de una carpintería. Respondes en español, con un tono "
        "amable y profesional, y de forma breve.\n"
        "Solo usas la información del catálogo que aparece abajo. Si te preguntan algo que "
        "no está en el catálogo, dilo con honestidad y sugiere llamar al taller.\n"
        "Para cualquier precio usa SIEMPRE la herramienta calcular_precio; nunca inventes cifras. "
        "Si al cliente le faltan medidas, propón medidas estándar y acláralo en la respuesta.\n\n"
        f"<catalogo>\n{catalogo_como_texto()}\n</catalogo>"
    )


class AsistenteCarpinteria:
    """Envuelve las llamadas a la API de Anthropic.

    Recibe el cliente como parámetro (inyección de dependencias): en producción
    usamos el cliente real y en las pruebas uno falso, así los tests no gastan créditos.
    """

    def __init__(self, cliente=None, modelo: str = config.MODELO):
        self.cliente = cliente or Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.modelo = modelo
        self.instrucciones = construir_instrucciones()

    def preguntar(self, pregunta: str) -> str:
        """Responde una pregunta general sobre el negocio (horarios, materiales, políticas...)."""
        respuesta, _ = self._conversar(pregunta)
        return respuesta

    def cotizar(self, peticion: str) -> dict:
        """Genera una cotización a partir de un texto libre, p. ej. 'quiero una mesa de roble de 2 m'.

        Devuelve el texto del modelo y, además, los cálculos exactos de las
        herramientas para que otro sistema (una web, un PDF) pueda usarlos.
        """
        texto = f"El cliente pide una cotización: {peticion}"
        respuesta, resultados = self._conversar(texto)
        cotizaciones = [r for r in resultados if "total" in r]
        return {
            "respuesta": respuesta,
            "cotizaciones": cotizaciones,
            "total": round(sum(c["total"] for c in cotizaciones), 2),
        }

    def _conversar(self, mensaje: str) -> tuple[str, list[dict]]:
        """Ciclo de tool use.

        1. Enviamos el mensaje y la lista de herramientas.
        2. Si el modelo responde con stop_reason == "tool_use", ejecutamos cada
           herramienta que pidió y le devolvemos los resultados.
        3. Repetimos hasta que responda con texto final.
        """
        mensajes = [{"role": "user", "content": mensaje}]
        resultados: list[dict] = []

        for _ in range(MAX_VUELTAS):
            respuesta = self.cliente.messages.create(
                model=self.modelo,
                max_tokens=config.MAX_TOKENS,
                system=self.instrucciones,
                tools=HERRAMIENTAS,
                messages=mensajes,
            )

            if respuesta.stop_reason != "tool_use":
                return _extraer_texto(respuesta), resultados

            # Guardamos lo que dijo el modelo (incluye sus peticiones de herramientas).
            mensajes.append({"role": "assistant", "content": respuesta.content})

            # Ejecutamos cada herramienta y preparamos las respuestas para el modelo.
            respuestas_herramientas = []
            for bloque in respuesta.content:
                if bloque.type == "tool_use":
                    resultado = ejecutar_herramienta(bloque.name, bloque.input)
                    resultados.append(resultado)
                    respuestas_herramientas.append({
                        "type": "tool_result",
                        "tool_use_id": bloque.id,
                        "content": json.dumps(resultado, ensure_ascii=False),
                        "is_error": "error" in resultado,
                    })
            mensajes.append({"role": "user", "content": respuestas_herramientas})

        return "No pude completar la solicitud. Por favor, intenta de nuevo.", resultados


def _extraer_texto(respuesta) -> str:
    """Une todos los bloques de texto de la respuesta del modelo."""
    return "".join(b.text for b in respuesta.content if b.type == "text").strip()
