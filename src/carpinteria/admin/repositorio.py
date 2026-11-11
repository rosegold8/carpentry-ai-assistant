"""Operaciones genéricas sobre cualquier recurso: listar, validar, guardar y borrar.

Todo pasa por SQLAlchemy con parámetros; los nombres de columna salen de recursos.py.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from . import modelos as m
from .recursos import POR_ENTIDAD, RECURSOS, Recurso

POR_PAGINA = 25
CENTIMOS = Decimal("0.01")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErrorGuardado(Exception):
    """Error de BD explicado para el usuario (duplicado, registro en uso...)."""


def recurso_o_404(nombre: str) -> Recurso:
    rec = RECURSOS.get(nombre)
    if rec is None:
        raise HTTPException(404, "Sección no encontrada")
    return rec


def obtener_o_404(db, rec: Recurso, registro_id: int):
    registro = db.get(rec.modelo, registro_id)
    if registro is None:
        raise HTTPException(404, f"No existe ese {rec.singular}")
    return registro


# --- Listado con búsqueda, filtros, orden y paginación ---

def _columna(rec: Recurso, nombre: str):
    return getattr(rec.modelo, nombre)


def _valor_filtro(campo, texto: str):
    if campo.tipo in ("ref", "entero"):
        return int(texto) if texto.isdigit() else None
    if campo.tipo == "booleano":
        return {"1": True, "0": False}.get(texto)
    if campo.tipo == "opciones":
        return texto if texto in campo.opciones else None
    return texto or None


def listar(db, rec: Recurso, q: str = "", filtros: dict | None = None, orden: str = "",
           pagina: int = 1, por_pagina: int = POR_PAGINA):
    consulta = select(rec.modelo)
    q = (q or "").strip()
    if q and rec.busqueda:
        patron = f"%{q}%"
        consulta = consulta.where(or_(*(_columna(rec, c).ilike(patron) for c in rec.busqueda)))
    for nombre, texto in (filtros or {}).items():
        campo = rec.campos_por_nombre.get(nombre)
        if nombre not in rec.filtros or campo is None or texto in (None, ""):
            continue
        valor = _valor_filtro(campo, str(texto))
        if valor is not None:
            consulta = consulta.where(_columna(rec, nombre) == valor)

    total = db.scalar(select(func.count()).select_from(consulta.subquery()))

    orden = orden or rec.orden
    nombre_orden = orden.lstrip("-")
    if nombre_orden != "id" and nombre_orden not in rec.campos_por_nombre:
        nombre_orden, orden = "id", "-id"  # lista blanca: nada del usuario llega al SQL
    col = _columna(rec, nombre_orden)
    consulta = consulta.order_by(col.desc() if orden.startswith("-") else col.asc(), rec.modelo.id.desc())

    pagina = max(1, pagina)
    filas = db.scalars(consulta.limit(por_pagina).offset((pagina - 1) * por_pagina)).all()
    return filas, total


def etiquetas_ref(db, rec: Recurso, filas) -> dict[str, dict[int, str]]:
    """Para cada campo `ref`, el texto que se muestra en lugar del ID."""
    resultado = {}
    for campo in rec.campos:
        if campo.tipo != "ref":
            continue
        ids = {getattr(f, campo.nombre) for f in filas} - {None}
        destino = RECURSOS[campo.ref]
        objetos = db.scalars(select(destino.modelo).where(destino.modelo.id.in_(ids))).all() if ids else []
        resultado[campo.nombre] = {o.id: destino.etiqueta(o) for o in objetos}
    return resultado


def opciones_ref(db, rec: Recurso, limite: int = 1000) -> dict[str, list[tuple[int, str]]]:
    """Opciones de los desplegables de claves foráneas en el formulario."""
    resultado = {}
    for campo in rec.campos:
        if campo.tipo == "ref":
            destino = RECURSOS[campo.ref]
            filas, _ = listar(db, destino, por_pagina=limite)
            resultado[campo.nombre] = [(f.id, destino.etiqueta(f)) for f in filas]
    return resultado


def hijos_de(db, rec: Recurso, registro) -> list[dict]:
    bloques = []
    for hijo in rec.hijos:
        rec_hijo = RECURSOS[hijo.recurso]
        filas = db.scalars(select(rec_hijo.modelo)
                           .where(getattr(rec_hijo.modelo, hijo.fk) == registro.id)
                           .order_by(rec_hijo.modelo.id.desc()).limit(100)).all()
        bloques.append({"recurso": rec_hijo, "fk": hijo.fk, "filas": filas,
                        "refs": etiquetas_ref(db, rec_hijo, filas)})
    return bloques


def documentos_de(db, entidad: str, entidad_id: int):
    return db.scalars(select(m.Documento)
                      .where(m.Documento.entidad == entidad, m.Documento.entidad_id == entidad_id)
                      .order_by(m.Documento.subido_en.desc())).all()


# --- Validación del formulario ---

def _decimal(texto: str) -> Decimal:
    return Decimal(texto.replace(" ", "").replace(",", ".")).quantize(CENTIMOS, ROUND_HALF_UP)


def convertir(db, rec: Recurso, form) -> tuple[dict, dict]:
    """Pasa los textos del formulario a valores de Python. Devuelve (datos, errores)."""
    datos, errores = {}, {}
    for campo in rec.campos:
        if campo.tipo == "booleano":
            datos[campo.nombre] = form.get(campo.nombre) in ("1", "on", "true")
            continue
        texto = str(form.get(campo.nombre) or "").strip()
        if not texto:
            if campo.requerido:
                errores[campo.nombre] = "Obligatorio"
            datos[campo.nombre] = None
            continue
        try:
            if campo.max_len and len(texto) > campo.max_len:
                raise ValueError(f"Máximo {campo.max_len} caracteres")
            if campo.tipo == "email" and not EMAIL.match(texto):
                raise ValueError("Email no válido")
            if campo.tipo == "entero":
                valor = int(texto)
            elif campo.tipo == "decimal":
                valor = _decimal(texto)
                if valor < 0:
                    raise ValueError("No puede ser negativo")
            elif campo.tipo == "fecha":
                valor = date.fromisoformat(texto)
            elif campo.tipo == "opciones":
                if texto not in campo.opciones:
                    raise ValueError("Opción no válida")
                valor = texto
            elif campo.tipo == "ref":
                valor = int(texto)
                if db.get(RECURSOS[campo.ref].modelo, valor) is None:
                    raise ValueError("No existe")
            else:
                valor = texto
            datos[campo.nombre] = valor
        except (ValueError, InvalidOperation) as error:
            mensaje = str(error) if not isinstance(error, InvalidOperation) else "Número no válido"
            errores[campo.nombre] = mensaje if mensaje and not mensaje.startswith("invalid") else "Valor no válido"
    return datos, errores


# --- Guardar y borrar ---

def _siguiente_numero(db, rec: Recurso, fecha: date | None) -> str:
    prefijo = f"{rec.prefijo_numero}-{(fecha or date.today()).year}-"
    ultimo = db.scalar(select(func.max(rec.modelo.numero)).where(rec.modelo.numero.like(f"{prefijo}%")))
    siguiente = int(ultimo.rsplit("-", 1)[1]) + 1 if ultimo and ultimo.rsplit("-", 1)[1].isdigit() else 1
    return f"{prefijo}{siguiente:04d}"


def recalcular_totales(db, rec: Recurso, registro) -> None:
    """Mantiene presupuestos.total y compras.total al día con sus líneas."""
    if rec.nombre == "presupuesto_detalles":
        rec, registro = RECURSOS["presupuestos"], db.get(m.Presupuesto, registro.presupuesto_id)
    elif rec.nombre == "compra_detalles":
        rec, registro = RECURSOS["compras"], db.get(m.Compra, registro.compra_id)
    if registro is None:
        return
    if rec.nombre == "presupuestos":
        lineas = db.scalars(select(m.PresupuestoDetalle)
                            .where(m.PresupuestoDetalle.presupuesto_id == registro.id)).all()
        if lineas:
            registro.total = sum((l.cantidad * l.precio_unitario * (1 + l.impuesto_pct / 100)
                                  for l in lineas), Decimal(0)).quantize(CENTIMOS, ROUND_HALF_UP)
    elif rec.nombre == "compras":
        lineas = db.scalars(select(m.CompraDetalle).where(m.CompraDetalle.compra_id == registro.id)).all()
        if lineas:
            registro.total = sum((l.cantidad * l.precio_unitario for l in lineas),
                                 Decimal(0)).quantize(CENTIMOS, ROUND_HALF_UP)


def guardar(db, rec: Recurso, registro, datos: dict, usuario_id: int | None = None):
    """Crea (registro=None) o actualiza un registro. Lanza ErrorGuardado si la BD lo rechaza."""
    nuevo = registro is None
    if nuevo:
        registro = rec.modelo()
        if rec.nombre == "presupuestos":
            registro.creado_por = usuario_id
    if rec.prefijo_numero and not datos.get("numero"):
        datos["numero"] = registro.numero if not nuevo else _siguiente_numero(db, rec, datos.get("fecha"))
    if rec.nombre == "facturas" and datos.get("total") is None and datos.get("base_imponible") is not None:
        datos["total"] = (datos["base_imponible"] * (1 + datos["impuesto_pct"] / 100)).quantize(
            CENTIMOS, ROUND_HALF_UP)
    if rec.nombre in ("presupuestos", "compras") and datos.get("total") is None:
        datos["total"] = registro.total if not nuevo and registro.total is not None else Decimal(0)
    for nombre, valor in datos.items():
        setattr(registro, nombre, valor)
    if nuevo:
        db.add(registro)
    try:
        db.flush()
        recalcular_totales(db, rec, registro)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ErrorGuardado("Ya existe un registro con ese valor único (NIF, número o email).") from error
    return registro


def borrar(db, rec: Recurso, registro) -> None:
    if rec.entidad and documentos_de(db, rec.entidad, registro.id):
        raise ErrorGuardado("Tiene archivos vinculados: desvincúlalos antes de borrarlo.")
    padre = None
    if rec.nombre == "presupuesto_detalles":
        padre = (RECURSOS["presupuestos"], db.get(m.Presupuesto, registro.presupuesto_id))
    elif rec.nombre == "compra_detalles":
        padre = (RECURSOS["compras"], db.get(m.Compra, registro.compra_id))
    try:
        db.delete(registro)
        db.flush()
        if padre and padre[1] is not None:
            recalcular_totales(db, *padre)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ErrorGuardado("No se puede borrar: otros registros dependen de él.") from error


def registro_de_entidad(db, entidad: str, entidad_id: int):
    rec = POR_ENTIDAD.get(entidad)
    return (rec, db.get(rec.modelo, entidad_id)) if rec else (None, None)
