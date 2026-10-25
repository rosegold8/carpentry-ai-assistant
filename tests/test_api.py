from fastapi.testclient import TestClient

from carpinteria.api import app, obtener_asistente


class AsistenteFalso:
    """Reemplaza al asistente real para probar solo la capa HTTP."""

    def preguntar(self, pregunta):
        return f"Respuesta a: {pregunta}"

    def cotizar(self, peticion):
        return {"respuesta": "Cotización lista", "cotizaciones": [{"total": 405}], "total": 405}


app.dependency_overrides[obtener_asistente] = AsistenteFalso
cliente = TestClient(app)


def test_raiz_sirve_la_interfaz_web():
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/cotizar" in r.text


def test_catalogo():
    datos = cliente.get("/catalogo").json()
    assert "roble" in datos["materiales"]
    assert datos["negocio"]["moneda"] == "USD"


def test_salud():
    assert cliente.get("/salud").json() == {"estado": "ok"}


def test_preguntar():
    r = cliente.post("/preguntar", json={"pregunta": "¿Qué maderas usan?"})
    assert r.status_code == 200
    assert r.json() == {"respuesta": "Respuesta a: ¿Qué maderas usan?"}


def test_cotizar():
    r = cliente.post("/cotizar", json={"peticion": "una mesa de roble"})
    assert r.status_code == 200
    assert r.json()["total"] == 405


def test_peticion_vacia_es_rechazada():
    r = cliente.post("/cotizar", json={"peticion": ""})
    assert r.status_code == 422
