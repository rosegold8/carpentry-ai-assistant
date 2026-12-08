"""Consultas SELECT al cotizador. Solo lectura, siempre con parámetros (sin concatenar texto)."""

from sqlalchemy import text

TIPOS_TRABAJO = ("armario", "mesa", "estanteria", "cocina", "puerta", "cajonera", "otro")


def plantillas(conn, tipo: str) -> list[dict]:
    filas = conn.execute(
        text(
            "SELECT id, codigo, nombre, tipo_trabajo, descripcion, ancho_ref_mm, alto_ref_mm, fondo_ref_mm "
            "FROM plantilla WHERE tipo_trabajo = :tipo AND ancho_ref_mm IS NOT NULL AND alto_ref_mm IS NOT NULL"
        ),
        {"tipo": tipo},
    ).mappings()
    return [dict(f) for f in filas]


def materiales_plantilla(conn, plantilla_id: int) -> list[dict]:
    """Materiales de la plantilla con la oferta vigente más barata (precio sin IVA por unidad base)."""
    filas = conn.execute(
        text(
            "SELECT m.id AS material_id, m.nombre, m.codigo, c.nombre AS categoria, m.unidad_base, "
            "       m.especie_tipo, pm.parte, pm.cantidad, pm.merma_pct, "
            "       b.precio_base_sin_iva, b.unidad_venta, b.factor_a_base "
            "FROM plantilla_material pm "
            "JOIN material m ON m.id = pm.material_id "
            "JOIN categoria c ON c.id = m.categoria_id "
            "JOIN v_mejor_precio_actual b ON b.material_id = m.id "
            "WHERE pm.plantilla_id = :pid ORDER BY pm.id"
        ),
        {"pid": plantilla_id},
    ).mappings()
    return [dict(f) for f in filas]


def tareas_plantilla(conn, plantilla_id: int) -> list[dict]:
    filas = conn.execute(
        text(
            "SELECT t.nombre, pt.horas, v.eur_hora "
            "FROM plantilla_tarea pt "
            "JOIN tipo_tarea t ON t.id = pt.tipo_tarea_id "
            "JOIN v_tarifa_actual v ON v.tipo_tarea_id = pt.tipo_tarea_id "
            "WHERE pt.plantilla_id = :pid ORDER BY pt.tipo_tarea_id"
        ),
        {"pid": plantilla_id},
    ).mappings()
    return [dict(f) for f in filas]


def buscar_material(conn, texto: str, categorias: tuple[str, ...], unidad_base: str | None = None) -> dict | None:
    """Material activo cuyo nombre/especie contiene `texto`, de las categorías dadas (el más barato)."""
    marcas = ", ".join(f":c{i}" for i in range(len(categorias)))
    parametros = {f"c{i}": c for i, c in enumerate(categorias)}
    parametros["q"] = f"%{texto.strip().lower()}%"
    filtro_unidad = ""
    if unidad_base:
        filtro_unidad = " AND m.unidad_base = :ub"
        parametros["ub"] = unidad_base
    fila = conn.execute(
        text(
            "SELECT m.id AS material_id, m.nombre, m.codigo, c.nombre AS categoria, m.unidad_base, "
            "       m.especie_tipo, b.precio_base_sin_iva, b.unidad_venta, b.factor_a_base "
            "FROM material m "
            "JOIN categoria c ON c.id = m.categoria_id "
            "JOIN v_mejor_precio_actual b ON b.material_id = m.id "
            f"WHERE c.nombre IN ({marcas}) "
            "  AND (LOWER(m.nombre) LIKE :q OR LOWER(COALESCE(m.especie_tipo, '')) LIKE :q)"
            + filtro_unidad +
            " "
            "ORDER BY b.precio_base_sin_iva LIMIT 1"
        ),
        parametros,
    ).mappings().first()
    return dict(fila) if fila else None
