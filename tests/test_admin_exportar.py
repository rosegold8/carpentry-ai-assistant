import io
from datetime import date
from decimal import Decimal

from openpyxl import load_workbook

from carpinteria.admin import modelos as m
from carpinteria.admin.recursos import RECURSOS


def _datos(db):
    laura = m.Cliente(nombre="Laura Gómez", ciudad="Caracas", email="laura@example.com")
    pedro = m.Cliente(nombre="=HYPERLINK(\"http://x\")", ciudad="Los Teques")
    db.add_all([laura, pedro])
    db.flush()
    db.add_all([
        m.Presupuesto(numero="P-2026-0001", cliente_id=laura.id, fecha=date(2026, 12, 1),
                      estado="borrador", total=Decimal("1250.50")),
        m.Presupuesto(numero="P-2026-0002", cliente_id=pedro.id, fecha=date(2026, 12, 2),
                      estado="enviado", total=Decimal("300")),
    ])
    db.commit()
    return laura


def _libro(respuesta):
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in respuesta.headers["content-disposition"]
    return load_workbook(io.BytesIO(respuesta.content))


def test_libro_completo_una_hoja_por_tabla(db, entrar):
    laura = _datos(db)
    wb = _libro(entrar().get("/admin/exportar/excel"))
    assert wb.sheetnames == ["Léeme"] + [r.titulo[:31] for r in RECURSOS.values()]
    ws = wb["Presupuestos"]
    cabecera = [c.value for c in ws[1]]
    assert cabecera[:4] == ["ID", "Número", "Cliente", "Cliente (ID)"]
    fila = {cabecera[i]: c.value for i, c in enumerate(ws[3])}  # orden por defecto: -fecha
    assert fila["Número"] == "P-2026-0001" and fila["Cliente"] == "Laura Gómez"
    assert fila["Cliente (ID)"] == laura.id and fila["Total (con impuestos)"] == 1250.5
    assert fila["Fecha"].date() == date(2026, 12, 1)


def test_texto_con_formula_no_se_ejecuta(db, entrar):
    _datos(db)
    ws = _libro(entrar().get("/admin/exportar/excel"))["Clientes"]
    nombres = [ws.cell(row=i, column=2) for i in range(2, ws.max_row + 1)]
    sospechoso = next(c for c in nombres if "HYPERLINK" in c.value)
    assert sospechoso.data_type == "s" and sospechoso.value.startswith("'=")


def test_libro_completo_solo_admin(db, entrar):
    r = entrar("editor@example.com", "editor").get("/admin/exportar/excel")
    assert r.status_code == 403


def test_lista_respeta_filtros(db, entrar):
    _datos(db)
    nav = entrar("editor@example.com", "editor")
    ws = _libro(nav.get("/admin/presupuestos/exportar?estado=enviado")).active
    assert ws.max_row == 2 and ws.cell(row=2, column=2).value == "P-2026-0002"
    assert 'href="/admin/presupuestos/exportar?estado=enviado"' in nav.get(
        "/admin/presupuestos?estado=enviado").text


def test_lista_csv_para_excel_en_espanol(db, entrar):
    _datos(db)
    r = entrar().get("/admin/presupuestos/exportar?formato=csv&q=0001")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    texto = r.content.decode("utf-8")
    assert texto.startswith("﻿ID;Número;Cliente;")
    lineas = texto.strip().splitlines()
    assert len(lineas) == 2 and "1250,50" in lineas[1] and "01/12/2026" in lineas[1]


def test_formato_y_recurso_no_validos(db, entrar):
    nav = entrar()
    assert nav.get("/admin/clientes/exportar?formato=pdf").status_code == 400
    assert nav.get("/admin/no-existe/exportar").status_code == 404
