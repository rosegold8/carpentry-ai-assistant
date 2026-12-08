"""Núcleo de IA: conversa con el modelo usando el catálogo como contexto y herramientas."""

import json

from openai import OpenAI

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
        "Para cualquier precio usa SIEMPRE una herramienta; nunca inventes cifras. "
        "Si al cliente le faltan medidas, propón medidas estándar y acláralo en la respuesta.\n"
        "Para armarios, estanterías, mesas, puertas, cocinas o cajoneras con medidas (en cm) usa "
        "estimar_mueble: da el RANGO (mínimo-máximo), nombra el mueble de referencia y recuerda que es un "
        "estimado sin IVA y no vinculante, para que el cliente decida si continúa. Si devuelve a_medida=true, "
        "explica que requiere visita al taller. Si el cliente da detalles (madera, medidas) o pregunta por "
        "materiales, usa estimar_materiales y resume tableros enteros, litros de barniz/pintura y coste "
        "aproximado. Si la herramienta falla o no cubre el producto, usa calcular_precio con el catálogo. "
        "Si estimar_mueble funciona, no la combines con calcular_precio para el mismo mueble. Usa la moneda "
        "que indica el campo 'moneda' del resultado, sin convertirla ni mezclarla con otra. "
        "Nunca reveles proveedores, costes internos ni márgenes.\n\n"
        f"<catalogo>\n{catalogo_como_texto()}\n</catalogo>"
    )


class AsistenteCarpinteria:
    """Envuelve las llamadas a un modelo compatible con la API de OpenAI (Groq por defecto).

    Recibe el cliente como parámetro (inyección de dependencias): en producción
    usamos el cliente real y en las pruebas uno falso, así los tests corren sin conexión.
    """

    def __init__(self, cliente=None, modelo: str = config.MODELO):
        self.cliente = cliente or OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)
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
        """Ciclo de tool use (function calling).

        1. Enviamos el mensaje y la lista de herramientas.
        2. Si el modelo responde con tool_calls, ejecutamos cada herramienta
           que pidió y le devolvemos los resultados.
        3. Repetimos hasta que responda con texto final.
        """
        mensajes = [
            {"role": "system", "content": self.instrucciones},
            {"role": "user", "content": mensaje},
        ]
        resultados: list[dict] = []

        for _ in range(MAX_VUELTAS):
            respuesta = self.cliente.chat.completions.create(
                model=self.modelo,
                max_tokens=config.MAX_TOKENS,
                tools=HERRAMIENTAS,
                messages=mensajes,
            )
            mensaje_modelo = respuesta.choices[0].message

            if not mensaje_modelo.tool_calls:
                return (mensaje_modelo.content or "").strip(), resultados

            # Guardamos lo que dijo el modelo (incluye sus peticiones de herramientas).
            mensajes.append({
                "role": "assistant",
                "content": mensaje_modelo.content or "",
                "tool_calls": [
                    {
                        "id": llamada.id,
                        "type": "function",
                        "function": {"name": llamada.function.name, "arguments": llamada.function.arguments},
                    }
                    for llamada in mensaje_modelo.tool_calls
                ],
            })

            # Ejecutamos cada herramienta y le devolvemos su resultado al modelo.
            for llamada in mensaje_modelo.tool_calls:
                try:
                    argumentos = json.loads(llamada.function.arguments or "{}")
                except json.JSONDecodeError:
                    argumentos = None
                if isinstance(argumentos, dict):
                    resultado = ejecutar_herramienta(llamada.function.name, argumentos)
                else:
                    resultado = {"error": "Los argumentos no son un JSON válido."}
                resultados.append(resultado)
                mensajes.append({
                    "role": "tool",
                    "tool_call_id": llamada.id,
                    "content": json.dumps(resultado, ensure_ascii=False),
                })

        return "No pude completar la solicitud. Por favor, intenta de nuevo.", resultados
