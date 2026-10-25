import json

from carpinteria.asistente import AsistenteCarpinteria

from conftest import llamada_herramienta, respuesta


def test_preguntar_devuelve_texto_del_modelo(cliente_falso):
    cliente = cliente_falso([respuesta("Abrimos sábados de 9:00 a 13:00.")])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    assert asistente.preguntar("¿Abren los sábados?") == "Abrimos sábados de 9:00 a 13:00."
    # El catálogo viaja como contexto en el mensaje de sistema.
    primer_mensaje = cliente.llamadas[0]["messages"][0]
    assert primer_mensaje["role"] == "system"
    assert "Roble Dorado" in primer_mensaje["content"]


def test_cotizar_ejecuta_la_herramienta_y_devuelve_el_total(cliente_falso):
    cliente = cliente_falso([
        respuesta(None, llamada_herramienta(
            "calcular_precio", {"producto": "mesa", "material": "roble", "largo_m": 2, "ancho_m": 1},
        )),
        respuesta("Tu mesa de roble cuesta 405 USD."),
    ])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    resultado = asistente.cotizar("quiero una mesa de roble de 2 m por 1 m")

    assert resultado["total"] == 405
    assert resultado["cotizaciones"][0]["material"] == "roble"
    assert resultado["respuesta"] == "Tu mesa de roble cuesta 405 USD."
    # En la segunda llamada el modelo recibe el resultado de la herramienta.
    ultimo_mensaje = cliente.llamadas[1]["messages"][-1]
    assert ultimo_mensaje["role"] == "tool"
    assert ultimo_mensaje["tool_call_id"] == "call_1"
    assert json.loads(ultimo_mensaje["content"])["total"] == 405


def test_cotizar_informa_errores_de_herramienta_al_modelo(cliente_falso):
    cliente = cliente_falso([
        respuesta(None, llamada_herramienta("consultar_stock", {"material": "oro"})),
        respuesta("No trabajamos con oro."),
    ])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    resultado = asistente.cotizar("una mesa de oro")

    assert resultado["total"] == 0
    assert "error" in json.loads(cliente.llamadas[1]["messages"][-1]["content"])
