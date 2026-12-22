"""PDF del presupuesto desde la ficha del panel (plantilla formato C)."""

from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select

from carpinteria.admin import modelos as m
from carpinteria.api import app

SOLICITUD = {"nombre": "María Pérez", "telefono": "0414-123.45.67", "mueble": "Un closet de dos puertas",
             "medidas": "2,40 x 2 m", "material": "Cedro", "zona": "Caracas",
             "zona_detalle": "Chacao", "email": ""}


def _presupuesto_con_lineas(nav, db, lineas):
    TestClient(app).post("/solicitudes", json=SOLICITUD)
    p = db.scalars(select(m.Presupuesto)).one()
    for desc, cantidad, precio, iva in lineas:
        r = nav.post("/admin/presupuesto_detalles/nuevo", {
            "presupuesto_id": p.id, "descripcion": desc, "cantidad": cantidad,
            "precio_unitario": precio, "impuesto_pct": iva})
        assert r.status_code == 303, r.text
    return p


def _texto(pdf: bytes) -> tuple[int, str]:
    lector = PdfReader(BytesIO(pdf))
    return len(lector.pages), "\n".join(pagina.extract_text() for pagina in lector.pages)


def test_pdf_con_total_anticipo_y_conceptos(db, entrar):
    nav = entrar(rol="editor")
    p = _presupuesto_con_lineas(nav, db, [("Closet de cedro 2,40 x 2 m", "1", "1200", "0"),
                                          ("Instalación", "1", "150", "0")])
    r = nav.get(f"/admin/presupuestos/{p.id}/pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    paginas, texto = _texto(r.content)
    assert paginas == 1
    for esperado in (p.numero, "María Pérez", "Closet de cedro 2,40 x 2 m", "Instalación",
                     "USD 1.350,00", "USD 810,00", "USD 540,00", "60 % al aprobar"):
        assert esperado in texto, esperado

    r = nav.get(f"/admin/presupuestos/{p.id}/pdf?descargar=1")
    assert r.headers["content-disposition"].startswith("attachment")
    assert p.numero in r.headers["content-disposition"]


def test_pdf_muestra_impuestos_si_los_hay(db, entrar):
    nav = entrar()
    p = _presupuesto_con_lineas(nav, db, [("Mesa de comedor", "1", "100", "16")])
    _, texto = _texto(nav.get(f"/admin/presupuestos/{p.id}/pdf").content)
    assert "Subtotal" in texto and "USD 16,00" in texto and "USD 116,00" in texto


def test_muchos_conceptos_ocupan_varias_paginas(db, entrar):
    nav = entrar()
    p = _presupuesto_con_lineas(nav, db, [(f"Módulo {i}", "1", "10", "0") for i in range(1, 31)])
    paginas, texto = _texto(nav.get(f"/admin/presupuestos/{p.id}/pdf").content)
    assert paginas >= 2
    assert "Módulo 1\n" in texto or "Módulo 1 " in texto
    assert "Módulo 30" in texto and "USD 300,00" in texto
    assert f"Página {paginas} de {paginas}" in texto


def test_borrador_sin_lineas_tambien_genera_pdf(db, entrar):
    nav = entrar()
    TestClient(app).post("/solicitudes", json=SOLICITUD)
    p = db.scalars(select(m.Presupuesto)).one()
    _, texto = _texto(nav.get(f"/admin/presupuestos/{p.id}/pdf").content)
    assert "Sin conceptos todavía" in texto


def test_ficha_enlaza_el_pdf_y_exige_sesion(db, entrar):
    nav = entrar()
    p = _presupuesto_con_lineas(nav, db, [("Repisa", "2", "30", "0")])
    assert f"/admin/presupuestos/{p.id}/pdf" in nav.get(f"/admin/presupuestos/{p.id}").text
    r = TestClient(app).get(f"/admin/presupuestos/{p.id}/pdf", follow_redirects=False)
    assert r.status_code in (303, 401, 403)
    assert nav.get("/admin/presupuestos/9999/pdf").status_code == 404
