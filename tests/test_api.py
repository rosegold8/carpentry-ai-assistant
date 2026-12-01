from fastapi.testclient import TestClient

from carpinteria.api import app, obtener_asistente


class AsistenteFalso:
    """Reemplaza al asistente real para probar solo la capa HTTP."""

    def preguntar(self, pregunta):
        return f"Respuesta a: {pregunta}"


app.dependency_overrides[obtener_asistente] = AsistenteFalso
cliente = TestClient(app)


def test_raiz_sirve_la_interfaz_web():
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/solicitudes" in r.text
    assert "/cotizar" not in r.text


def test_catalogo_publico_sin_precios():
    datos = cliente.get("/catalogo").json()
    assert "roble" in datos["materiales"]
    assert "stock_m2" in datos["materiales"]["roble"]
    assert "precio_m2" not in datos["materiales"]["roble"]
    assert "mano_de_obra" not in datos["productos"]["mesa"]


def test_salud():
    assert cliente.get("/salud").json() == {"estado": "ok"}


def test_preguntar():
    r = cliente.post("/preguntar", json={"pregunta": "¿Qué maderas usan?"})
    assert r.status_code == 200
    assert r.json() == {"respuesta": "Respuesta a: ¿Qué maderas usan?"}


def test_cotizar_automatico_ya_no_existe():
    assert cliente.post("/cotizar", json={"peticion": "una mesa de roble"}).status_code in (404, 405)


def test_pregunta_vacia_es_rechazada():
    r = cliente.post("/preguntar", json={"pregunta": ""})
    assert r.status_code == 422
