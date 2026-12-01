import json

from carpinteria.asistente import RESPUESTA_SIN_PRECIO, AsistenteCarpinteria, quitar_precios

from conftest import llamada_herramienta, respuesta


def test_preguntar_devuelve_texto_del_modelo(cliente_falso):
    cliente = cliente_falso([respuesta("Abrimos sábados de 9:00 a 13:00.")])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    assert asistente.preguntar("¿Abren los sábados?") == "Abrimos sábados de 9:00 a 13:00."
    # El catálogo viaja como contexto en el mensaje de sistema.
    primer_mensaje = cliente.llamadas[0]["messages"][0]
    assert primer_mensaje["role"] == "system"
    assert "DecoJerry" in primer_mensaje["content"]


def test_el_chat_no_ve_precios_ni_herramientas_de_precio(cliente_falso):
    cliente = cliente_falso([respuesta("Trabajamos cedro, roble, pino, nogal y MDF.")])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    asistente.preguntar("¿Qué maderas tienen?")

    llamada = cliente.llamadas[0]
    # Su única herramienta es la base de conocimiento: ni calcular_precio ni consultar_stock.
    assert [h["function"]["name"] for h in llamada["tools"]] == ["search_knowledge_base"]
    sistema = llamada["messages"][0]["content"]
    assert "precio_m2" not in sistema and "mano_de_obra" not in sistema
    assert "NUNCA des precios" in sistema


def test_el_chat_oculta_una_cifra_si_el_modelo_se_la_salta(cliente_falso):
    cliente = cliente_falso([respuesta("Una mesa de roble sale por unos 405 USD.")])
    asistente = AsistenteCarpinteria(cliente=cliente, modelo="modelo-de-prueba")

    assert asistente.preguntar("¿Cuánto cuesta una mesa?") == RESPUESTA_SIN_PRECIO


def test_quitar_precios():
    for texto in ("Cuesta $300", "Unos 1.200 dólares", "Sale en 80 USD", "Son 50 Bs", "US$ 90 aprox."):
        assert quitar_precios(texto) == RESPUESTA_SIN_PRECIO, texto
    for texto in ("Pedimos un anticipo del 50%.", "La entrega tarda unos 20 días.",
                  "Una mesa de 2 m por 1 m", "La entrega es gratuita en pedidos mayores a 500 USD."):
        assert quitar_precios(texto) == texto, texto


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


def test_el_chat_no_ejecuta_calcular_precio_aunque_el_modelo_lo_pida(cliente_falso):
    cliente = cliente_falso([
        respuesta(None, llamada_herramienta("calcular_precio", {"producto": "mesa", "material": "roble",
                                                                "largo_m": 2, "ancho_m": 1})),
        respuesta("Rellena el formulario y te enviamos el presupuesto."),
    ])

    AsistenteCarpinteria(cliente=cliente, modelo="m").preguntar("¿Cuánto cuesta una mesa?")

    resultado = json.loads(cliente.llamadas[1]["messages"][-1]["content"])
    assert "total" not in resultado and "no disponible" in resultado["error"]
