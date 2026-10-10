from carpinteria.asistente import AsistenteCarpinteria

from conftest import bloque_herramienta, bloque_texto, respuesta


def test_preguntar_devuelve_texto_del_modelo(cliente_falso):
    cliente = cliente_falso([respuesta(bloque_texto("Abrimos sábados de 9:00 a 13:00."))])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    assert asistente.preguntar("¿Abren los sábados?") == "Abrimos sábados de 9:00 a 13:00."
    # El catálogo viaja como contexto en el prompt de sistema.
    assert "Roble Dorado" in cliente.llamadas[0]["system"]


def test_cotizar_ejecuta_la_herramienta_y_devuelve_el_total(cliente_falso):
    cliente = cliente_falso([
        respuesta(
            bloque_herramienta("calcular_precio", {"producto": "mesa", "material": "roble", "largo_m": 2, "ancho_m": 1}),
            stop_reason="tool_use",
        ),
        respuesta(bloque_texto("Tu mesa de roble cuesta 405 USD.")),
    ])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    resultado = asistente.cotizar("quiero una mesa de roble de 2 m por 1 m")

    assert resultado["total"] == 405
    assert resultado["cotizaciones"][0]["material"] == "roble"
    assert resultado["respuesta"] == "Tu mesa de roble cuesta 405 USD."
    # En la segunda llamada el modelo recibe el resultado de la herramienta.
    ultimo_mensaje = cliente.llamadas[1]["messages"][-1]
    assert ultimo_mensaje["content"][0]["type"] == "tool_result"
    assert ultimo_mensaje["content"][0]["is_error"] is False


def test_cotizar_informa_errores_de_herramienta_al_modelo(cliente_falso):
    cliente = cliente_falso([
        respuesta(bloque_herramienta("consultar_stock", {"material": "oro"}), stop_reason="tool_use"),
        respuesta(bloque_texto("No trabajamos con oro.")),
    ])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    resultado = asistente.cotizar("una mesa de oro")

    assert resultado["total"] == 0
    assert cliente.llamadas[1]["messages"][-1]["content"][0]["is_error"] is True
