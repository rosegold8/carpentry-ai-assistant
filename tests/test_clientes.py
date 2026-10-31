import sqlite3

from fastapi.testclient import TestClient

from carpinteria import admin, clientes
from carpinteria.api import app


def test_script_crea_20_clientes_ficticios(tmp_path):
    ruta = tmp_path / "clientes.db"
    clientes.inicializar_db(ruta)
    filas = clientes.listar_clientes(ruta)
    assert len(filas) == 20
    assert all(c["email"].split("@")[1].startswith("example.") for c in filas)
    assert len({c["email"] for c in filas}) == 20


def test_script_se_puede_ejecutar_dos_veces(tmp_path):
    ruta = tmp_path / "clientes.db"
    with sqlite3.connect(ruta) as conexion:
        script = clientes.RUTA_SCRIPT.read_text(encoding="utf-8")
        conexion.executescript(script)
        conexion.executescript(script)
        assert conexion.execute("SELECT COUNT(*) FROM clientes").fetchone()[0] == 20


def test_panel_admin_muestra_clientes(tmp_path, monkeypatch):
    ruta = tmp_path / "clientes.db"
    monkeypatch.setattr(admin, "listar_clientes", lambda: clientes.listar_clientes(ruta))
    cliente = TestClient(app)

    r = cliente.get("/admin")
    assert r.status_code == 200
    assert "lucia.marrero@example.com" in r.text
    assert r.text.count("data-activo=") == 20  # una fila por cliente
    assert "<svg" in r.text  # gráfico de altas por mes

    assert len(cliente.get("/admin/clientes").json()) == 20


def test_panel_admin_escapa_html(monkeypatch):
    malicioso = {
        "id": 1, "nombre": "<script>", "apellidos": "X", "email": "a@example.com",
        "telefono": "1", "ciudad": "C", "fecha_registro": "2026-01-01", "activo": True,
    }
    monkeypatch.setattr(admin, "listar_clientes", lambda: [malicioso])
    html = TestClient(app).get("/admin").text
    assert "<script> X" not in html and "&lt;script&gt;" in html


def test_resumen_negocio_calcula_indicadores(tmp_path):
    ruta = tmp_path / "clientes.db"
    filas = clientes.listar_clientes(ruta)
    catalogo = {
        "negocio": {"moneda": "USD"},
        "materiales": {
            "pino": {"precio_m2": 10, "stock_m2": 100},
            "nogal": {"precio_m2": 50, "stock_m2": 5},
        },
    }
    datos = admin.resumen_negocio(filas, catalogo)

    assert datos["clientes"]["total"] == 20
    assert datos["clientes"]["activos"] == 17
    assert datos["clientes"]["porcentaje_activos"] == 85
    meses = datos["clientes"]["altas_por_mes"]
    assert sum(m["altas"] for m in meses) == 20
    assert meses[0]["mes"] == "2025-01" and meses[-1]["mes"] == "2026-04"
    assert datos["inventario"]["valor_total"] == 10 * 100 + 50 * 5
    assert datos["inventario"]["alertas"] == ["nogal"]


def test_resumen_json(tmp_path, monkeypatch):
    ruta = tmp_path / "clientes.db"
    monkeypatch.setattr(admin, "listar_clientes", lambda: clientes.listar_clientes(ruta))
    r = TestClient(app).get("/admin/resumen")
    assert r.status_code == 200
    assert r.json()["clientes"]["total"] == 20
