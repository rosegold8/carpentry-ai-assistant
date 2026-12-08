"""Estimación de muebles y materiales con las plantillas del cotizador.

Todo el cálculo es determinista (el modelo de IA solo extrae parámetros y redacta).
Reglas, para poder explicarlas al cliente:
- Se elige la plantilla del mismo tipo cuyas medidas de referencia más se parecen.
- Se escalan las cantidades por la superficie del mueble: k = A / A_ref con A = 2(an·al + al·fo + an·fo).
  Tableros, cantos, tornillería, cola y acabado ∝ k; herrajes fijos (varilla ∝ ancho); mano de obra ∝ k^0,7.
- Se aplica la merma de la plantilla y los márgenes de config. El resultado es un RANGO (± %).
- Nunca se devuelven proveedores, costes internos ni márgenes.
"""

import math

from .. import config
from . import consultas

MADERA_CATEGORIAS = ("tablero", "madera maciza")
_ESCALA_SUPERFICIE = {"tablero", "madera maciza", "canto", "tornillería", "adhesivo", "acabado"}


class SinPlantilla(ValueError):
    """No hay plantilla adecuada: el mueble es a medida y requiere visita."""


def superficie_m2(ancho_mm: float, alto_mm: float, fondo_mm: float) -> float:
    return 2 * (ancho_mm * alto_mm + alto_mm * fondo_mm + ancho_mm * fondo_mm) / 1_000_000


def distancia(plantilla: dict, ancho_mm: float, alto_mm: float, fondo_mm: float | None) -> float:
    """Mayor diferencia relativa entre las medidas pedidas y las de referencia (0 = idéntico)."""
    pares = [(ancho_mm, plantilla["ancho_ref_mm"]), (alto_mm, plantilla["alto_ref_mm"])]
    if fondo_mm and plantilla.get("fondo_ref_mm"):
        pares.append((fondo_mm, plantilla["fondo_ref_mm"]))
    return max(abs(pedida - ref) / ref for pedida, ref in pares)


def elegir_plantilla(conn, tipo: str, ancho_mm: float, alto_mm: float, fondo_mm: float | None):
    candidatas = consultas.plantillas(conn, tipo)
    if not candidatas:
        raise SinPlantilla(f"No hay plantillas de '{tipo}' en el cotizador; es un trabajo a medida.")
    mejor = min(candidatas, key=lambda p: distancia(p, ancho_mm, alto_mm, fondo_mm))
    dist = distancia(mejor, ancho_mm, alto_mm, fondo_mm)
    if dist > config.ESTIMADO_UMBRAL_DISTANCIA:
        raise SinPlantilla(
            f"Las medidas se alejan {dist:.0%} de la plantilla más parecida ({mejor['nombre']}): "
            "es un trabajo a medida y conviene una visita."
        )
    return mejor, dist


def _sustituir_madera(conn, materiales: list[dict], madera: str | None, supuestos: list[str]) -> None:
    """Cambia el material de tablero/madera más usado por la madera que pide el cliente."""
    if not madera:
        return
    nuevo = consultas.buscar_material(conn, madera, MADERA_CATEGORIAS, unidad_base="m2")
    candidatos = [m for m in materiales if m["categoria"] in MADERA_CATEGORIAS and m["unidad_base"] == "m2"]
    if not nuevo or nuevo["unidad_base"] != "m2" or not candidatos:
        supuestos.append(f"No tengo '{madera}' en la lista de precios: se usa el material estándar de la plantilla.")
        return
    principal = max(candidatos, key=lambda m: m["cantidad"])
    principal.update({k: nuevo[k] for k in ("material_id", "nombre", "codigo", "especie_tipo",
                                           "precio_base_sin_iva", "unidad_venta", "factor_a_base")})
    supuestos.append(f"Material principal sustituido por: {nuevo['nombre']}.")


def _lineas_materiales(materiales: list[dict], k: float, ancho_rel: float) -> list[dict]:
    lineas = []
    for m in materiales:
        factor = k if m["categoria"] in _ESCALA_SUPERFICIE else (ancho_rel if m["unidad_base"] == "m" else 1.0)
        cantidad = float(m["cantidad"]) * factor
        total = cantidad * (1 + float(m["merma_pct"]) / 100)
        coste = total * float(m["precio_base_sin_iva"])
        lineas.append({
            "material": m["nombre"],
            "categoria": m["categoria"],
            "unidad": m["unidad_base"],
            "cantidad_con_merma": round(total, 2),
            "coste": round(coste, 2),
            "_unidad_venta": m["unidad_venta"],
            "_factor": float(m["factor_a_base"]),
            "_precio_base": float(m["precio_base_sin_iva"]),
        })
    return lineas


def _datos_comunes(conn, tipo, ancho_cm, alto_cm, fondo_cm, madera):
    if min(ancho_cm, alto_cm) <= 0 or (fondo_cm is not None and fondo_cm <= 0):
        raise consultas_error("Las medidas deben ser mayores que cero.")
    ancho_mm, alto_mm = ancho_cm * 10, alto_cm * 10
    fondo_mm = fondo_cm * 10 if fondo_cm else None
    plantilla, dist = elegir_plantilla(conn, tipo.strip().lower(), ancho_mm, alto_mm, fondo_mm)
    fondo_usado = fondo_mm or plantilla["fondo_ref_mm"] or 0
    supuestos = []
    if not fondo_mm:
        supuestos.append(f"Fondo no indicado: se asume {fondo_usado / 10:g} cm (el de la plantilla).")
    a = superficie_m2(ancho_mm, alto_mm, fondo_usado)
    a_ref = superficie_m2(plantilla["ancho_ref_mm"], plantilla["alto_ref_mm"], plantilla["fondo_ref_mm"] or fondo_usado)
    k = a / a_ref
    materiales = consultas.materiales_plantilla(conn, plantilla["id"])
    _sustituir_madera(conn, materiales, madera, supuestos)
    lineas = _lineas_materiales(materiales, k, ancho_mm / plantilla["ancho_ref_mm"])
    return plantilla, dist, a, k, lineas, supuestos


def consultas_error(mensaje: str):
    from ..herramientas import ErrorHerramienta  # import perezoso: evita ciclo con herramientas.py
    return ErrorHerramienta(mensaje)


def estimar_mueble(conn, tipo: str, ancho_cm: float, alto_cm: float, fondo_cm: float | None = None,
                   madera: str | None = None, cantidad: int = 1) -> dict:
    """Presupuesto estimado (rango) de un mueble a partir de la plantilla más parecida."""
    if cantidad < 1:
        raise consultas_error("La cantidad debe ser al menos 1.")
    plantilla, dist, _a, k, lineas, supuestos = _datos_comunes(conn, tipo, ancho_cm, alto_cm, fondo_cm, madera)

    coste_material = sum(l["coste"] for l in lineas)
    horas = [(float(t["horas"]) * k ** 0.7, float(t["eur_hora"])) for t in consultas.tareas_plantilla(conn, plantilla["id"])]
    coste_mano = sum(float(h) * eur for h, eur in horas)
    venta = coste_material * (1 + config.COTIZADOR_MARGEN_MATERIAL / 100) \
        + coste_mano * (1 + config.COTIZADOR_MARGEN_MANO_OBRA / 100)
    venta *= cantidad
    rango = config.ESTIMADO_RANGO_PCT / 100
    horas_totales = sum(float(h) for h, _ in horas) * cantidad

    supuestos += [
        f"Plantilla de referencia: {plantilla['nombre']} (escalada x{k:.2f} por superficie).",
        "Precio sin IVA, orientativo y no vinculante; el precio final se confirma tras ver medidas y acabados.",
    ]
    return {
        "mueble": plantilla["nombre"],
        "similitud_medidas": f"{(1 - dist):.0%}",
        "cantidad": cantidad,
        "total": round(venta, 2),
        "total_minimo": round(venta * (1 - rango), 2),
        "total_maximo": round(venta * (1 + rango), 2),
        "moneda": config.COTIZADOR_MONEDA,
        "horas_trabajo_aprox": round(horas_totales, 1),
        "supuestos": supuestos,
    }


def estimar_materiales(conn, tipo: str, ancho_cm: float, alto_cm: float, fondo_cm: float | None = None,
                       madera: str | None = None, acabado: str | None = None, manos: int = 2) -> dict:
    """Cantidades aproximadas de madera (tableros enteros), pintura/barniz y demás materiales."""
    if manos < 1:
        raise consultas_error("Las manos de acabado deben ser al menos 1.")
    plantilla, _dist, area, k, lineas, supuestos = _datos_comunes(conn, tipo, ancho_cm, alto_cm, fondo_cm, madera)

    materiales = []
    for l in lineas:
        fila = {"material": l["material"], "unidad": l["unidad"],
                "cantidad": l["cantidad_con_merma"], "coste_aprox": l["coste"]}
        if l["_unidad_venta"] == "pliego":  # tableros: se compran enteros
            pliegos = math.ceil(l["cantidad_con_merma"] / l["_factor"] - 1e-9)
            fila["tableros_enteros"] = pliegos
            fila["coste_tableros_enteros"] = round(pliegos * l["_factor"] * l["_precio_base"], 2)
        materiales.append(fila)

    resultado = {
        "mueble": plantilla["nombre"],
        "materiales": materiales,
        "coste_materiales_aprox": round(sum(l["coste"] for l in lineas), 2),
        "moneda": config.COTIZADOR_MONEDA,
        "supuestos": supuestos + [
            f"Plantilla de referencia: {plantilla['nombre']} (escalada x{k:.2f}). Incluye merma de corte.",
            "Precios sin IVA; cantidades orientativas.",
        ],
    }

    if acabado:
        litros = area * 0.9 * manos / config.RENDIMIENTO_ACABADO_M2_L  # 0,9: no se acaba toda la superficie
        producto = consultas.buscar_material(conn, acabado, ("acabado",))
        extra = {"tipo": acabado, "manos": manos, "litros": round(litros, 2)}
        if producto:
            extra["producto"] = producto["nombre"]
            extra["coste_aprox"] = round(litros * float(producto["precio_base_sin_iva"]), 2)
        else:
            extra["nota"] = "Sin precio de este acabado en la lista; solo se estima la cantidad."
        extra["base"] = f"rendimiento {config.RENDIMIENTO_ACABADO_M2_L:g} m2/l por mano sobre ~90 % de la superficie"
        resultado["acabado"] = extra
    return resultado
