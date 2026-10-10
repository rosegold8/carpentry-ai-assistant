import pytest

from carpinteria.herramientas import (
    ErrorHerramienta,
    calcular_precio,
    consultar_stock,
    ejecutar_herramienta,
)


def test_calcular_precio_mesa_de_roble():
    # 2 x 1 = 2 m2; x 1.5 (factor mesa) = 3 m2; x 85 (roble) = 255; + 150 mano de obra = 405
    resultado = calcular_precio("mesa", "roble", 2, 1)
    assert resultado["madera_necesaria_m2"] == 3
    assert resultado["precio_unitario"] == 405
    assert resultado["total"] == 405


def test_calcular_precio_multiplica_por_cantidad():
    resultado = calcular_precio("silla", "pino", 0.5, 0.5, cantidad=4)
    assert resultado["total"] == resultado["precio_unitario"] * 4


def test_calcular_precio_ignora_mayusculas():
    assert calcular_precio("Mesa", "ROBLE", 2, 1)["total"] == 405


def test_material_inexistente_lanza_error():
    with pytest.raises(ErrorHerramienta, match="Opciones válidas"):
        calcular_precio("mesa", "plastico", 2, 1)


def test_medidas_invalidas_lanzan_error():
    with pytest.raises(ErrorHerramienta):
        calcular_precio("mesa", "pino", 0, 1)


def test_consultar_stock():
    assert consultar_stock("nogal") == {"material": "nogal", "stock_m2": 8, "disponible": True}


def test_ejecutar_herramienta_devuelve_error_como_dato():
    resultado = ejecutar_herramienta("consultar_stock", {"material": "oro"})
    assert "error" in resultado


def test_ejecutar_herramienta_desconocida():
    assert "error" in ejecutar_herramienta("borrar_todo", {})
