"""Pruebas del estimador del cotizador con SQLite en memoria (esquema y datos de BaseDatos/db)."""

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from carpinteria import herramientas
from carpinteria.cotizador import db as db_cotizador

DB_DIR = Path(__file__).resolve().parents[2] / "BaseDatos" / "db"
pytestmark = pytest.mark.skipif(not (DB_DIR / "schema.sql").exists(), reason="no está BaseDatos/db")


@pytest.fixture
def cotizador(monkeypatch):
    raw = sqlite3.connect(":memory:", check_same_thread=False)
    raw.executescript((DB_DIR / "schema.sql").read_text(encoding="utf-8"))
    raw.executescript((DB_DIR / "seed.sql").read_text(encoding="utf-8"))
    for col in ("ancho_ref_mm", "alto_ref_mm", "fondo_ref_mm"):
        raw.execute(f"ALTER TABLE plantilla ADD COLUMN {col} INTEGER")
    raw.execute("UPDATE plantilla SET ancho_ref_mm=1000, alto_ref_mm=2000, fondo_ref_mm=500 WHERE codigo='ARM-2P-100'")
    raw.execute("UPDATE plantilla SET ancho_ref_mm=800, alto_ref_mm=1800, fondo_ref_mm=300 WHERE codigo='EST-PINO-80'")
    raw.commit()
    motor = create_engine("sqlite://", creator=lambda: raw, poolclass=StaticPool)
    monkeypatch.setattr(db_cotizador, "motor", lambda: motor)
    monkeypatch.setattr(db_cotizador, "configurado", lambda: True)


def test_armario_de_referencia_da_rango_coherente(cotizador):
    r = herramientas.estimar_mueble("armario", 100, 200, 50)
    assert r["mueble"].startswith("Armario 2 puertas")
    assert r["total_minimo"] < r["total"] < r["total_maximo"]
    assert 450 < r["total"] < 800  # coste de la plantilla ~500 + márgenes
    assert "proveedor" not in str(r).lower()


def test_armario_mas_grande_cuesta_mas(cotizador):
    base = herramientas.estimar_mueble("armario", 100, 200, 50)["total"]
    grande = herramientas.estimar_mueble("armario", 120, 220, 60)["total"]
    assert grande > base


def test_cantidad_multiplica(cotizador):
    uno = herramientas.estimar_mueble("estanteria", 80, 180, 30)["total"]
    tres = herramientas.estimar_mueble("estanteria", 80, 180, 30, cantidad=3)["total"]
    assert tres == pytest.approx(uno * 3, abs=0.05)


def test_medidas_muy_distintas_son_a_medida(cotizador):
    r = herramientas.estimar_mueble("armario", 400, 300, 80)
    assert r["a_medida"] is True


def test_tipo_sin_plantilla_es_a_medida(cotizador):
    assert herramientas.estimar_mueble("cocina", 300, 240)["a_medida"] is True


def test_materiales_tableros_enteros_y_barniz(cotizador):
    r = herramientas.estimar_materiales("estanteria", 90, 190, 30, madera="pino", acabado="barniz", manos=2)
    tablero = next(m for m in r["materiales"] if "tableros_enteros" in m or "pino" in m["material"].lower())
    assert r["acabado"]["litros"] > 0
    assert r["acabado"]["producto"].lower().startswith("barniz")
    assert r["coste_materiales_aprox"] > 0
    assert tablero


def test_madera_desconocida_se_avisa(cotizador):
    r = herramientas.estimar_materiales("armario", 100, 200, 50, madera="ebano")
    assert any("ebano" in s for s in r["supuestos"])


def test_sin_configurar_devuelve_error_controlado(monkeypatch):
    monkeypatch.setattr(db_cotizador, "configurado", lambda: False)
    r = herramientas.ejecutar_herramienta("estimar_mueble", {"tipo": "armario", "ancho_cm": 100, "alto_cm": 200})
    assert "error" in r and "calcular_precio" in r["error"]
