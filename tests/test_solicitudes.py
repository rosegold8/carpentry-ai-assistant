"""Formulario público → presupuesto en borrador → precio en el panel → WhatsApp."""

import html
from urllib.parse import parse_qs, urlparse
import re

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from carpinteria import solicitudes
from carpinteria.admin import modelos as m
from carpinteria.api import app

publico = TestClient(app)

SOLICITUD = {"nombre": "María Pérez", "telefono": "0414-123.45.67", "mueble": "Un closet de dos puertas",
             "medidas": "2,40 x 2 m", "material": "Cedro", "zona": "Caracas", "zona_detalle": "Chacao", "email": ""}


@pytest.fixture(autouse=True)
def _sin_limite():
    solicitudes._envios.clear()
    yield
    solicitudes._envios.clear()


def test_crea_cliente_y_presupuesto_en_borrador_sin_precio(db):
    r = publico.post("/solicitudes", json=SOLICITUD)
    assert r.status_code == 201, r.text
    assert r.json()["numero"].startswith("P-")
    assert "María" in r.json()["mensaje"]

    p = db.scalars(select(m.Presupuesto)).one()
    assert p.estado == "borrador"
    assert p.total == 0
    assert "Un closet de dos puertas" in p.solicitud and "Chacao" in p.solicitud
    c = db.get(m.Cliente, p.cliente_id)
    assert c.nombre == "María Pérez"
    assert c.telefono == "+584141234567"
    assert c.email is None


def test_campos_ampliados_llegan_al_borrador(db):
    manana = date.today() + timedelta(days=30)
    r = publico.post("/solicitudes", json={**SOLICITUD, "medidas": "", "tipo_mueble": "Clóset",
                                           "ancho_cm": 240, "alto_cm": "200", "fondo_cm": 60.5,
                                           "zona": "Caracas", "zona_detalle": "Chacao",
                                           "fecha_deseada": manana.isoformat()})
    assert r.status_code == 201, r.text
    assert "lunes a sábado" in r.json()["mensaje"] and "decojerry21@gmail.com" in r.json()["mensaje"]
    p = db.scalars(select(m.Presupuesto)).one()
    assert "Tipo: Clóset" in p.solicitud
    assert "Medidas: 240 cm ancho × 200 cm alto × 60,5 cm fondo" in p.solicitud
    assert "Zona: Caracas · Chacao" in p.solicitud
    assert f"Lo necesita para: {manana:%d/%m/%Y}" in p.solicitud
    assert db.get(m.Cliente, p.cliente_id).ciudad == "Caracas · Chacao"


def test_campos_opcionales_vacios_desde_el_formulario(db):
    r = publico.post("/solicitudes", json={**SOLICITUD, "tipo_mueble": "", "ancho_cm": "", "alto_cm": "",
                                           "fondo_cm": "", "zona": "", "zona_detalle": "", "fecha_deseada": ""})
    assert r.status_code == 201, r.text


def test_reutiliza_el_cliente_con_el_mismo_telefono(db):
    publico.post("/solicitudes", json=SOLICITUD)
    publico.post("/solicitudes", json={**SOLICITUD, "telefono": "+58 414 1234567", "email": "maria@example.com",
                                       "mueble": "Una mesa"})
    assert len(db.scalars(select(m.Cliente)).all()) == 1
    assert len(db.scalars(select(m.Presupuesto)).all()) == 2
    assert db.scalars(select(m.Cliente)).one().email == "maria@example.com"


@pytest.mark.parametrize("cambio", [{"telefono": "123"}, {"mueble": ""}, {"nombre": ""},
                                    {"email": "no-es-email"}, {"tipo_mueble": "Nave espacial"},
                                    {"zona": "Marte"}, {"ancho_cm": -5}, {"alto_cm": 5000},
                                    {"fecha_deseada": (date.today() - timedelta(days=1)).isoformat()}])
def test_datos_no_validos(db, cambio):
    assert publico.post("/solicitudes", json={**SOLICITUD, **cambio}).status_code == 422
    assert db.scalars(select(m.Presupuesto)).all() == []


def test_bot_que_rellena_la_trampa_no_crea_nada(db):
    r = publico.post("/solicitudes", json={**SOLICITUD, "empresa": "Spam S.A."})
    assert r.status_code == 201
    assert db.scalars(select(m.Presupuesto)).all() == []


def test_limite_de_envios_por_ip(db):
    for _ in range(solicitudes.MAX_POR_HORA):
        assert publico.post("/solicitudes", json=SOLICITUD).status_code == 201
    assert publico.post("/solicitudes", json=SOLICITUD).status_code == 429


def test_panel_cuenta_las_solicitudes_por_revisar(db, entrar):
    publico.post("/solicitudes", json=SOLICITUD)
    nav = entrar()
    r = nav.get("/admin")
    assert "Solicitudes por revisar" in r.text
    assert "/admin/presupuestos?estado=borrador" in r.text


def test_whatsapp_desactivado_hasta_poner_precio(db, entrar):
    publico.post("/solicitudes", json=SOLICITUD)
    p = db.scalars(select(m.Presupuesto)).one()
    nav = entrar()
    r = nav.get(f"/admin/presupuestos/{p.id}")
    assert r.status_code == 200
    assert "web.whatsapp.com" not in r.text
    assert "Pon el precio" in r.text
    assert "Un closet de dos puertas" in r.text  # la solicitud se ve en la ficha


def test_precio_whatsapp_y_marcar_enviado(db, entrar):
    publico.post("/solicitudes", json=SOLICITUD)
    p = db.scalars(select(m.Presupuesto)).one()
    nav = entrar()
    r = nav.post("/admin/presupuesto_detalles/nuevo", {
        "presupuesto_id": p.id, "descripcion": "Closet de cedro 2,40 x 2 m", "cantidad": "1",
        "precio_unitario": "1200", "impuesto_pct": "0"})
    assert r.status_code == 303, r.text

    r = nav.get(f"/admin/presupuestos/{p.id}")
    enlace = html.unescape(re.search(r'href="(https://web\.whatsapp\.com/send\?[^"]+)"', r.text).group(1))
    q = parse_qs(urlparse(enlace).query)
    assert q["phone"] == ["584141234567"]
    texto = q["text"][0]
    assert texto.startswith("Hola María, le escribimos de DecoJerry.")
    assert p.numero in texto
    assert "Closet de cedro 2,40 x 2 m: 1 x 1.200,00 USD" in texto
    assert "Total: 1.200,00 USD" in texto

    r = nav.post(f"/admin/presupuestos/{p.id}/enviado")
    assert r.status_code == 303
    db.expire_all()
    assert db.get(m.Presupuesto, p.id).estado == "enviado"
    assert "Marcar como enviado" not in nav.get(f"/admin/presupuestos/{p.id}").text


def test_marcar_enviado_exige_sesion_y_csrf(db, entrar):
    publico.post("/solicitudes", json=SOLICITUD)
    p = db.scalars(select(m.Presupuesto)).one()
    anonimo = TestClient(app)
    r = anonimo.post(f"/admin/presupuestos/{p.id}/enviado", follow_redirects=False)
    assert r.status_code in (303, 401, 403)
    nav = entrar()
    r = nav.http.post(f"/admin/presupuestos/{p.id}/enviado", data={"csrf_token": "x" * 64},
                      follow_redirects=False)
    assert r.status_code in (400, 403)
    db.expire_all()
    assert db.get(m.Presupuesto, p.id).estado == "borrador"
