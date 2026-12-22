"""Importación única de la BD del cotizador (`cotizador_carpinteria`) a la BD del panel.

Copia, sin tocar la base de origen (se lee con el usuario de solo lectura):
- cliente            → clientes (la dirección va a «notas»)
- proveedor          → proveedores
- material + precio  → productos tipo «material» (precio vigente más barato, sin IVA, por unidad base)
- tipo_tarea + tarifa→ productos tipo «servicio» («Mano de obra: …», por hora)
- presupuesto + líneas → presupuestos + presupuesto_detalles (estado «caducado» pasa a «rechazado»)

Las plantillas no se copian: el chat cotizador las sigue leyendo de su base.

Duplicados: un registro que ya existe en el panel no se copia otra vez (se puede repetir la
importación sin crear dobles). Clientes: mismo NIF, email, teléfono o nombre. Proveedores y
productos: mismo nombre. Presupuestos: mismo número. Los precios se copian tal cual, en la
moneda del cotizador: revísalos antes de usarlos en un presupuesto real.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, text

from ..admin import modelos as m

CENT = Decimal("0.01")


def normalizar(texto) -> str:
    """'  María  GARCÍA ' → 'maria garcia' (para comparar nombres)."""
    if not texto:
        return ""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def solo_digitos(texto) -> str:
    digitos = re.sub(r"\D", "", str(texto or ""))
    return digitos[-9:] if len(digitos) >= 7 else ""  # sin prefijo de país; ignora números cortos


def dinero(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _recortar(texto, largo):
    return str(texto)[:largo] if texto else None


@dataclass
class Informe:
    """Qué se copia y qué se salta, por tabla. Se imprime igual en modo prueba y al aplicar."""
    nuevos: dict[str, list[str]] = field(default_factory=dict)
    duplicados: dict[str, list[str]] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def nuevo(self, tabla, texto):
        self.nuevos.setdefault(tabla, []).append(texto)

    def duplicado(self, tabla, texto):
        self.duplicados.setdefault(tabla, []).append(texto)

    def texto(self, aplicado: bool) -> str:
        lineas = ["IMPORTACIÓN APLICADA" if aplicado else "MODO PRUEBA: no se ha escrito nada"]
        for tabla in ("clientes", "proveedores", "productos", "presupuestos"):
            nuevos, dup = self.nuevos.get(tabla, []), self.duplicados.get(tabla, [])
            lineas.append(f"\n{tabla}: {len(nuevos)} nuevos, {len(dup)} ya existían (no se copian)")
            lineas += [f"  + {t}" for t in nuevos]
            lineas += [f"  = {t}" for t in dup]
        if self.avisos:
            lineas.append("\nAvisos:")
            lineas += [f"  ! {a}" for a in self.avisos]
        return "\n".join(lineas)


class _Indice:
    """Claves de lo que ya hay en el panel (y de lo que se va añadiendo) para detectar duplicados."""

    def __init__(self):
        self._claves: dict[str, dict[str, object]] = {}

    def buscar(self, tipo, claves):
        tabla = self._claves.get(tipo, {})
        return next((tabla[c] for c in claves if c and c in tabla), None)

    def añadir(self, tipo, claves, valor):
        tabla = self._claves.setdefault(tipo, {})
        for c in claves:
            if c:
                tabla.setdefault(c, valor)


def _claves_cliente(nif, email, telefono, nombre):
    return [f"nif:{normalizar(nif)}" if nif else "", f"email:{normalizar(email)}" if email else "",
            f"tel:{solo_digitos(telefono)}" if solo_digitos(telefono) else "",
            f"nombre:{normalizar(nombre)}" if nombre else ""]


def _filas(origen, sql, **parametros):
    return [dict(f) for f in origen.execute(text(sql), parametros).mappings()]


def _clientes(origen, db, indice, informe) -> dict[int, int | None]:
    for c in db.scalars(select(m.Cliente)):
        indice.añadir("cliente", _claves_cliente(c.nif, c.email, c.telefono, c.nombre), c)
    ids = {}
    for f in _filas(origen, "SELECT id, nombre, nif, email, telefono, direccion FROM cliente ORDER BY id"):
        claves = _claves_cliente(f["nif"], f["email"], f["telefono"], f["nombre"])
        existente = indice.buscar("cliente", claves)
        if existente is not None:
            informe.duplicado("clientes", f"{f['nombre']} (ya está como «{existente.nombre}»)")
            ids[f["id"]] = existente
            continue
        cliente = m.Cliente(nombre=_recortar(f["nombre"], 150), nif=_recortar(f["nif"], 20) or None,
                            email=_recortar(f["email"], 190), telefono=_recortar(f["telefono"], 30),
                            notas=f"Dirección (del cotizador): {f['direccion']}" if f["direccion"] else None)
        db.add(cliente)
        indice.añadir("cliente", claves, cliente)
        informe.nuevo("clientes", f["nombre"])
        ids[f["id"]] = cliente
    return ids


def _proveedores(origen, db, indice, informe):
    for p in db.scalars(select(m.Proveedor)):
        indice.añadir("proveedor", [normalizar(p.nombre)], p)
    for f in _filas(origen, "SELECT nombre, contacto_email, contacto_telefono FROM proveedor ORDER BY id"):
        clave = normalizar(f["nombre"])
        if indice.buscar("proveedor", [clave]) is not None:
            informe.duplicado("proveedores", f["nombre"])
            continue
        proveedor = m.Proveedor(nombre=_recortar(f["nombre"], 150), email=_recortar(f["contacto_email"], 190),
                                telefono=_recortar(f["contacto_telefono"], 30))
        db.add(proveedor)
        indice.añadir("proveedor", [clave], proveedor)
        informe.nuevo("proveedores", f["nombre"])


def _productos(origen, db, indice, informe, moneda):
    for p in db.scalars(select(m.Producto)):
        indice.añadir("producto", [f"{p.tipo}:{normalizar(p.nombre)}"], p)
    materiales = _filas(origen,
                        "SELECT m.nombre, m.unidad_base, m.activo, b.precio_base_sin_iva "
                        "FROM material m LEFT JOIN v_mejor_precio_actual b ON b.material_id = m.id ORDER BY m.id")
    tarifas = _filas(origen, "SELECT nombre, eur_hora FROM v_tarifa_actual ORDER BY tipo_tarea_id")
    candidatos = [("material", f["nombre"], f["unidad_base"], f["precio_base_sin_iva"], bool(f["activo"]))
                  for f in materiales]
    candidatos += [("servicio", f"Mano de obra: {f['nombre']}", "h", f["eur_hora"], True) for f in tarifas]
    for tipo, nombre, unidad, precio, activo in candidatos:
        clave = f"{tipo}:{normalizar(nombre)}"
        if indice.buscar("producto", [clave]) is not None:
            informe.duplicado("productos", nombre)
            continue
        if precio is None:
            informe.avisos.append(f"«{nombre}» no tiene precio vigente en el cotizador: se copia a 0.")
        producto = m.Producto(nombre=_recortar(nombre, 150), tipo=tipo, unidad=_recortar(unidad, 20) or "ud",
                              precio=dinero(precio), activo=activo)
        db.add(producto)
        indice.añadir("producto", [clave], producto)
        informe.nuevo("productos", f"{nombre}: {dinero(precio)} {moneda}/{unidad}")


ESTADOS = {"borrador": "borrador", "enviado": "enviado", "aceptado": "aceptado",
           "rechazado": "rechazado", "caducado": "rechazado"}


def _presupuestos(origen, db, clientes, informe, usuario_id, moneda):
    existentes = set(db.scalars(select(m.Presupuesto.numero)))
    cabeceras = _filas(origen,
                       "SELECT p.id, p.numero, p.cliente_id, p.fecha, p.validez_dias, p.estado, p.notas, "
                       "       p.descuento_pct, p.iva_pct, t.total, t.subtotal_venta "
                       "FROM presupuesto p JOIN v_presupuesto_totales t ON t.presupuesto_id = p.id ORDER BY p.id")
    for f in cabeceras:
        numero = str(f["numero"])[:20]
        if numero in existentes:
            informe.duplicado("presupuestos", numero)
            continue
        cliente = clientes.get(f["cliente_id"])
        if cliente is None:
            informe.avisos.append(f"Presupuesto {numero}: su cliente no existe en el cotizador; no se copia.")
            continue
        fecha = f["fecha"] if isinstance(f["fecha"], date) else date.fromisoformat(str(f["fecha"]))
        notas = [f"Importado del cotizador: nº {f['numero']}, estado «{f['estado']}», importes en {moneda}."]
        if f["notas"]:
            notas.append(str(f["notas"]))
        presupuesto = m.Presupuesto(numero=numero, cliente_id=cliente.id, fecha=fecha,
                                    valido_hasta=fecha + timedelta(days=int(f["validez_dias"] or 30)),
                                    estado=ESTADOS.get(f["estado"], "borrador"), total=dinero(f["total"]),
                                    creado_por=usuario_id, solicitud="\n".join(notas))
        db.add(presupuesto)
        db.flush()  # para tener presupuesto.id en las líneas
        iva = Decimal(str(f["iva_pct"]))
        for l in _filas(origen, "SELECT descripcion, cantidad_total, venta_total FROM presupuesto_linea "
                                "WHERE presupuesto_id = :pid ORDER BY orden, id", pid=f["id"]):
            cantidad = Decimal(str(l["cantidad_total"] or 0))
            unitario = Decimal(str(l["venta_total"] or 0)) / cantidad if cantidad else Decimal(0)
            presupuesto_linea(db, presupuesto, l["descripcion"], cantidad, unitario, iva)
        if f["descuento_pct"]:
            descuento = -dinero(Decimal(str(f["subtotal_venta"])) * Decimal(str(f["descuento_pct"])) / 100)
            presupuesto_linea(db, presupuesto, f"Descuento {f['descuento_pct']} %", Decimal(1), descuento, iva)
        if f["estado"] == "caducado":
            informe.avisos.append(f"Presupuesto {numero}: estaba «caducado»; en el panel queda «rechazado».")
        existentes.add(numero)
        informe.nuevo("presupuestos", f"{numero} · {cliente.nombre} · {dinero(f['total'])} {moneda}")


def presupuesto_linea(db, presupuesto, descripcion, cantidad, unitario, iva):
    db.add(m.PresupuestoDetalle(presupuesto_id=presupuesto.id,
                                descripcion=_recortar(descripcion, 255) or "-",
                                cantidad=cantidad.quantize(CENT, rounding=ROUND_HALF_UP),
                                precio_unitario=dinero(unitario), impuesto_pct=iva))


def importar(origen, db, aplicar: bool = False, usuario_id: int | None = None, moneda: str = "EUR") -> Informe:
    """Lee `origen` (conexión al cotizador) y copia al panel (`db`, sesión). Sin `aplicar`, deshace todo."""
    informe = Informe()
    try:
        indice = _Indice()
        clientes = _clientes(origen, db, indice, informe)
        _proveedores(origen, db, indice, informe)
        _productos(origen, db, indice, informe, moneda)
        db.flush()
        _presupuestos(origen, db, clientes, informe, usuario_id, moneda)
        db.flush()
        if aplicar:
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
    return informe
