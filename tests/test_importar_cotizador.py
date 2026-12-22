"""Importación única del cotizador a la base del panel (datos de ejemplo, precios ficticios)."""

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.pool import StaticPool

from carpinteria.admin import modelos as m
from carpinteria.cotizador.importar import importar, normalizar, solo_digitos

DB_DIR = Path(__file__).resolve().parent / "datos" / "cotizador"


@pytest.fixture
def origen():
    raw = sqlite3.connect(":memory:", check_same_thread=False)
    raw.executescript((DB_DIR / "schema.sql").read_text(encoding="utf-8"))
    raw.executescript((DB_DIR / "seed.sql").read_text(encoding="utf-8"))
    raw.commit()
    motor = create_engine("sqlite://", creator=lambda: raw, poolclass=StaticPool)
    with motor.connect() as conn:
        yield conn


def _cuenta(db, modelo):
    return db.scalar(select(func.count()).select_from(modelo))


def _esperado(origen, tabla):
    from sqlalchemy import text
    return origen.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar()


def test_modo_prueba_no_escribe(db, origen):
    informe = importar(origen, db)
    assert informe.nuevos["clientes"] and informe.nuevos["productos"]
    assert _cuenta(db, m.Cliente) == 0 and _cuenta(db, m.Producto) == 0 and _cuenta(db, m.Presupuesto) == 0
    assert "MODO PRUEBA" in informe.texto(aplicado=False)


def test_aplicar_copia_todo(db, origen):
    importar(origen, db, aplicar=True)
    assert _cuenta(db, m.Cliente) == _esperado(origen, "cliente")
    assert _cuenta(db, m.Proveedor) == _esperado(origen, "proveedor")
    materiales = db.scalars(select(m.Producto).where(m.Producto.tipo == "material")).all()
    servicios = db.scalars(select(m.Producto).where(m.Producto.tipo == "servicio")).all()
    assert len(materiales) == _esperado(origen, "material")
    assert len(servicios) == _esperado(origen, "tipo_tarea")
    assert all(s.nombre.startswith("Mano de obra:") and s.unidad == "h" for s in servicios)
    assert any(p.precio > 0 for p in materiales)


def test_presupuesto_con_lineas_y_total(db, origen):
    from sqlalchemy import text
    total = origen.execute(text("SELECT total FROM v_presupuesto_totales WHERE numero='2026-0001'")).scalar()
    importar(origen, db, aplicar=True)
    p = db.scalar(select(m.Presupuesto).where(m.Presupuesto.numero == "2026-0001"))
    assert p.total == Decimal(str(total)).quantize(Decimal("0.01"))
    estado = origen.execute(text("SELECT estado FROM presupuesto WHERE numero='2026-0001'")).scalar()
    assert p.estado == estado and "Importado del cotizador" in p.solicitud
    lineas = db.scalars(select(m.PresupuestoDetalle).where(m.PresupuestoDetalle.presupuesto_id == p.id)).all()
    assert len(lineas) == _esperado(origen, "presupuesto_linea") + 1  # + línea de descuento (3 %)
    base = sum(l.cantidad * l.precio_unitario for l in lineas)
    assert abs(base * Decimal("1.21") - p.total) < Decimal("1")  # redondeos por línea


def test_repetir_no_duplica(db, origen):
    importar(origen, db, aplicar=True)
    antes = [_cuenta(db, t) for t in (m.Cliente, m.Proveedor, m.Producto, m.Presupuesto)]
    informe = importar(origen, db, aplicar=True)
    assert [_cuenta(db, t) for t in (m.Cliente, m.Proveedor, m.Producto, m.Presupuesto)] == antes
    assert not any(informe.nuevos.values())


def test_cliente_existente_por_email_no_se_duplica(db, origen):
    db.add(m.Cliente(nombre="María García", email="MARIA@example.com"))
    db.commit()
    informe = importar(origen, db, aplicar=True)
    assert _cuenta(db, m.Cliente) == 1
    assert "María García" in informe.duplicados["clientes"][0]
    # su presupuesto se cuelga del cliente que ya existía
    assert db.scalar(select(m.Presupuesto.cliente_id)) == db.scalar(select(m.Cliente.id))


def test_normalizar():
    assert normalizar("  María   GARCÍA ") == "maria garcia"
    assert solo_digitos("+58 412-923-8414") == solo_digitos("0412 9238414")
    assert solo_digitos("123") == ""
