import re
from datetime import date
from decimal import Decimal

from carpinteria.admin import modelos as m
from carpinteria.admin import repositorio as repo
from carpinteria.admin.recursos import RECURSOS


def _cliente(db, nombre="Laura Gómez", ciudad="Madrid", **kw):
    c = m.Cliente(nombre=nombre, ciudad=ciudad, email=f"{nombre.split()[0].lower()}@example.com", **kw)
    db.add(c)
    db.commit()
    return c


def test_todas_las_secciones_cargan(db, entrar):
    nav = entrar()
    assert nav.get("/admin").status_code == 200
    for nombre in RECURSOS:
        assert nav.get(f"/admin/{nombre}").status_code == 200, nombre
        assert nav.get(f"/admin/{nombre}/nuevo").status_code == 200, nombre
    assert nav.get("/admin/usuarios").status_code == 200
    assert nav.get("/admin/no-existe").status_code == 404


def test_crear_editar_y_ver_cliente(db, entrar):
    nav = entrar("editor@example.com", "editor")
    r = nav.post("/admin/clientes/nuevo", {"nombre": "Carlos Ruiz", "email": "carlos@example.com",
                                           "telefono": "555-0102", "ciudad": "Toledo"})
    assert r.status_code == 303
    cliente = db.query(m.Cliente).one()
    assert r.headers["location"] == f"/admin/clientes/{cliente.id}?msg=creado"

    r = nav.post(f"/admin/clientes/{cliente.id}/editar", {"nombre": "Carlos Ruiz", "ciudad": "Madrid"})
    assert r.status_code == 303
    db.refresh(cliente)
    assert cliente.ciudad == "Madrid" and cliente.email is None
    assert "Carlos Ruiz" in nav.get(f"/admin/clientes/{cliente.id}").text


def test_validacion_del_formulario(db, entrar):
    nav = entrar()
    r = nav.post("/admin/clientes/nuevo", {"nombre": "", "email": "no-es-email"})
    assert r.status_code == 400
    assert "Obligatorio" in r.text and "Email no válido" in r.text
    assert db.query(m.Cliente).count() == 0


def test_busqueda_filtros_y_orden(db, entrar):
    for nombre, ciudad in [("Laura Gómez", "Madrid"), ("Marta Sánchez", "Segovia"), ("Javier Molina", "Madrid")]:
        _cliente(db, nombre, ciudad)
    rec = RECURSOS["clientes"]
    filas, total = repo.listar(db, rec, q="marta")
    assert total == 1 and filas[0].nombre == "Marta Sánchez"
    filas, total = repo.listar(db, rec, filtros={"ciudad": "Madrid"}, orden="-nombre")
    assert [f.nombre for f in filas] == ["Laura Gómez", "Javier Molina"]
    # Una columna que no está en la lista blanca no llega al SQL.
    filas, _ = repo.listar(db, rec, orden="nombre; DROP TABLE clientes")
    assert len(filas) == 3

    html = entrar().get("/admin/clientes?q=<script>alert(1)</script>").text
    assert "<script>alert(1)</script>" not in html  # Jinja escapa todo


def test_paginacion(db, entrar):
    for i in range(30):
        db.add(m.Cliente(nombre=f"Cliente {i:02d}"))
    db.commit()
    nav = entrar()
    assert len(re.findall(r'href="/admin/clientes/\d+"', nav.get("/admin/clientes").text)) == 25
    assert "Página 2 de 2" in nav.get("/admin/clientes?pagina=2").text


def test_numeracion_y_total_de_presupuestos(db, entrar):
    cliente = _cliente(db)
    nav = entrar()
    for _ in range(2):
        nav.post("/admin/presupuestos/nuevo", {"cliente_id": str(cliente.id), "fecha": "2026-11-10",
                                               "estado": "borrador"})
    p1, p2 = db.query(m.Presupuesto).order_by(m.Presupuesto.id).all()
    assert (p1.numero, p2.numero) == ("P-2026-0001", "P-2026-0002")
    assert p1.creado_por is not None

    r = nav.post("/admin/presupuesto_detalles/nuevo", {
        "presupuesto_id": str(p1.id), "descripcion": "Armario a medida", "cantidad": "2",
        "precio_unitario": "100,50", "impuesto_pct": "21", "volver": f"/admin/presupuestos/{p1.id}"})
    assert r.headers["location"] == f"/admin/presupuestos/{p1.id}?msg=creado"
    db.refresh(p1)
    assert p1.total == Decimal("243.21")  # 2 × 100,50 × 1,21


def test_total_de_factura_se_calcula(db, entrar):
    cliente = _cliente(db)
    entrar().post("/admin/facturas/nuevo", {"cliente_id": str(cliente.id), "fecha": "2026-03-01",
                                            "base_imponible": "1000", "impuesto_pct": "21", "estado": "emitida"})
    factura = db.query(m.Factura).one()
    assert factura.numero == "F-2026-0001" and factura.total == Decimal("1210.00")


def test_editor_no_borra_y_admin_si(db, entrar, crear_usuario):
    cliente = _cliente(db)
    editor = entrar("editor@example.com", "editor")
    assert editor.post(f"/admin/clientes/{cliente.id}/borrar").status_code == 403
    assert db.query(m.Cliente).count() == 1

    from conftest import Navegador
    crear_usuario()
    admin = Navegador("admin@example.com")
    assert admin.post(f"/admin/clientes/{cliente.id}/borrar").status_code == 303
    assert db.query(m.Cliente).count() == 0


def test_no_borra_si_tiene_registros_dependientes(db, entrar):
    cliente = _cliente(db)
    db.add(m.Presupuesto(numero="P-2026-0001", cliente_id=cliente.id, fecha=date(2026, 1, 1)))
    db.commit()
    r = entrar().post(f"/admin/clientes/{cliente.id}/borrar")
    assert r.status_code == 409 and "dependen" in r.text


def test_nif_duplicado_se_explica(db, entrar):
    _cliente(db, nif="12345678Z")
    r = entrar().post("/admin/clientes/nuevo", {"nombre": "Otro", "nif": "12345678Z"})
    assert r.status_code == 400 and "Ya existe" in r.text


def test_redireccion_abierta_bloqueada(db, entrar):
    r = entrar().post("/admin/clientes/nuevo", {"nombre": "X", "volver": "https://malo.example"})
    assert r.headers["location"].startswith("/admin/clientes/")


def test_panel_muestra_indicadores(db, entrar):
    cliente = _cliente(db)
    db.add(m.Factura(numero="F-2026-0001", cliente_id=cliente.id, fecha=date.today(),
                     base_imponible=Decimal(100), impuesto_pct=Decimal(21), total=Decimal("121.00")))
    db.commit()
    html = entrar().get("/admin").text
    assert "121,00" in html and "Pendiente de cobro" in html
