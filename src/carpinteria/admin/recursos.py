"""Definición del CRUD de cada tabla: campos, búsqueda, filtros y relaciones.

Las rutas genéricas (rutas/crud.py) y el repositorio leen esta definición, así que
añadir una tabla al panel es añadir una entrada aquí. Los nombres de columna que
llegan en la URL (orden, filtros) se validan siempre contra esta lista blanca.
"""

from dataclasses import dataclass, field
from typing import Callable

from . import modelos as m


@dataclass(frozen=True)
class Campo:
    nombre: str
    etiqueta: str
    # texto, textarea, email, tel, entero, decimal, fecha, booleano, opciones, ref
    tipo: str = "texto"
    requerido: bool = False
    opciones: tuple[str, ...] = ()
    ref: str | None = None          # recurso al que apunta una clave foránea
    en_lista: bool = True           # se muestra como columna en el listado
    max_len: int | None = None
    ayuda: str = ""


@dataclass(frozen=True)
class Hijo:
    recurso: str     # p. ej. "contactos"
    fk: str          # columna del hijo que apunta al padre, p. ej. "cliente_id"


@dataclass(frozen=True)
class Recurso:
    nombre: str                     # segmento de la URL: /admin/<nombre>
    modelo: type
    titulo: str
    singular: str
    grupo: str
    campos: tuple[Campo, ...]
    etiqueta: Callable[[object], str]
    busqueda: tuple[str, ...] = ()
    filtros: tuple[str, ...] = ()
    orden: str = "-id"
    entidad: str | None = None      # valor de documentos.entidad si admite archivos
    hijos: tuple[Hijo, ...] = ()
    prefijo_numero: str | None = None   # numeración automática (P-2026-0001)
    en_menu: bool = True
    campos_por_nombre: dict = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "campos_por_nombre", {c.nombre: c for c in self.campos})

    @property
    def columnas(self) -> tuple[Campo, ...]:
        return tuple(c for c in self.campos if c.en_lista)


def _txt(nombre, etiqueta, **kw):
    return Campo(nombre, etiqueta, "texto", **kw)


ESTADOS_PRESUPUESTO = ("borrador", "enviado", "aceptado", "rechazado")

_LISTA = [
    Recurso(
        "clientes", m.Cliente, "Clientes", "cliente", "Clientes",
        campos=(
            _txt("nombre", "Nombre", requerido=True, max_len=150),
            _txt("nif", "NIF", max_len=20, en_lista=False),
            Campo("email", "Email", "email", max_len=190),
            Campo("telefono", "Teléfono", "tel", max_len=30),
            _txt("ciudad", "Ciudad", max_len=100),
            Campo("notas", "Notas", "textarea", en_lista=False),
        ),
        etiqueta=lambda r: r.nombre,
        busqueda=("nombre", "email", "nif", "telefono"),
        filtros=("ciudad",),
        orden="nombre",
        entidad="cliente",
        hijos=(Hijo("contactos", "cliente_id"), Hijo("direcciones", "cliente_id"),
               Hijo("presupuestos", "cliente_id"), Hijo("facturas", "cliente_id"),
               Hijo("contratos", "cliente_id")),
    ),
    Recurso(
        "contactos", m.Contacto, "Contactos", "contacto", "Clientes",
        campos=(
            Campo("cliente_id", "Cliente", "ref", requerido=True, ref="clientes"),
            _txt("nombre", "Nombre", requerido=True, max_len=150),
            _txt("cargo", "Cargo", max_len=100),
            Campo("email", "Email", "email", max_len=190),
            Campo("telefono", "Teléfono", "tel", max_len=30),
        ),
        etiqueta=lambda r: r.nombre,
        busqueda=("nombre", "email", "telefono"),
        filtros=("cliente_id",),
        orden="nombre",
    ),
    Recurso(
        "direcciones", m.Direccion, "Direcciones", "dirección", "Clientes",
        campos=(
            Campo("cliente_id", "Cliente", "ref", requerido=True, ref="clientes"),
            Campo("tipo", "Tipo", "opciones", requerido=True, opciones=("facturacion", "obra")),
            _txt("linea", "Dirección", requerido=True, max_len=200),
            _txt("cp", "CP", max_len=10),
            _txt("ciudad", "Ciudad", requerido=True, max_len=100),
            _txt("provincia", "Provincia", max_len=100, en_lista=False),
        ),
        etiqueta=lambda r: f"{r.linea}, {r.ciudad}",
        busqueda=("linea", "ciudad", "cp"),
        filtros=("tipo", "cliente_id"),
        orden="ciudad",
    ),
    Recurso(
        "productos", m.Producto, "Productos", "producto", "Catálogo",
        campos=(
            _txt("nombre", "Nombre", requerido=True, max_len=150),
            Campo("tipo", "Tipo", "opciones", requerido=True, opciones=("material", "producto", "servicio")),
            _txt("unidad", "Unidad", requerido=True, max_len=20, ayuda="ud, m², ml, h…"),
            Campo("precio", "Precio", "decimal", requerido=True),
            Campo("impuesto_id", "Impuesto", "ref", ref="impuestos"),
            Campo("activo", "Activo", "booleano"),
        ),
        etiqueta=lambda r: r.nombre,
        busqueda=("nombre",),
        filtros=("tipo", "activo"),
        orden="nombre",
    ),
    Recurso(
        "impuestos", m.Impuesto, "Impuestos", "impuesto", "Catálogo",
        campos=(
            _txt("nombre", "Nombre", requerido=True, max_len=50),
            Campo("porcentaje", "Porcentaje", "decimal", requerido=True),
        ),
        etiqueta=lambda r: f"{r.nombre} ({r.porcentaje}%)",
        busqueda=("nombre",),
        orden="nombre",
    ),
    Recurso(
        "presupuestos", m.Presupuesto, "Presupuestos", "presupuesto", "Ventas",
        campos=(
            _txt("numero", "Número", max_len=20, ayuda="Vacío = se numera solo (P-AAAA-0001)"),
            Campo("cliente_id", "Cliente", "ref", requerido=True, ref="clientes"),
            Campo("fecha", "Fecha", "fecha", requerido=True),
            Campo("valido_hasta", "Válido hasta", "fecha", en_lista=False),
            Campo("estado", "Estado", "opciones", requerido=True, opciones=ESTADOS_PRESUPUESTO),
            Campo("total", "Total (con impuestos)", "decimal", ayuda="Se recalcula con las líneas"),
            Campo("solicitud", "Solicitud del cliente", "textarea", en_lista=False,
                  ayuda="Lo que pidió el cliente en el formulario de la web"),
        ),
        etiqueta=lambda r: r.numero,
        busqueda=("numero",),
        filtros=("estado", "cliente_id"),
        orden="-fecha",
        entidad="presupuesto",
        hijos=(Hijo("presupuesto_detalles", "presupuesto_id"), Hijo("facturas", "presupuesto_id"),
               Hijo("contratos", "presupuesto_id")),
        prefijo_numero="P",
    ),
    Recurso(
        "presupuesto_detalles", m.PresupuestoDetalle, "Líneas de presupuesto", "línea", "Ventas",
        campos=(
            Campo("presupuesto_id", "Presupuesto", "ref", requerido=True, ref="presupuestos"),
            Campo("producto_id", "Producto", "ref", ref="productos"),
            _txt("descripcion", "Descripción", requerido=True, max_len=255),
            Campo("cantidad", "Cantidad", "decimal", requerido=True),
            Campo("precio_unitario", "Precio unitario", "decimal", requerido=True),
            Campo("impuesto_pct", "Impuesto %", "decimal", requerido=True),
        ),
        etiqueta=lambda r: r.descripcion,
        busqueda=("descripcion",),
        filtros=("presupuesto_id",),
        en_menu=False,
    ),
    Recurso(
        "facturas", m.Factura, "Facturas", "factura", "Ventas",
        campos=(
            _txt("numero", "Número", max_len=20, ayuda="Vacío = se numera solo (F-AAAA-0001)"),
            Campo("cliente_id", "Cliente", "ref", requerido=True, ref="clientes"),
            Campo("presupuesto_id", "Presupuesto", "ref", ref="presupuestos", en_lista=False),
            Campo("fecha", "Fecha", "fecha", requerido=True),
            Campo("base_imponible", "Base imponible", "decimal", requerido=True, en_lista=False),
            Campo("impuesto_pct", "Impuesto %", "decimal", requerido=True, en_lista=False),
            Campo("total", "Total", "decimal", ayuda="Vacío = base + impuesto"),
            Campo("estado", "Estado", "opciones", requerido=True, opciones=("emitida", "pagada", "anulada")),
        ),
        etiqueta=lambda r: r.numero,
        busqueda=("numero",),
        filtros=("estado", "cliente_id"),
        orden="-fecha",
        entidad="factura",
        prefijo_numero="F",
    ),
    Recurso(
        "contratos", m.Contrato, "Contratos", "contrato", "Ventas",
        campos=(
            _txt("titulo", "Título", requerido=True, max_len=150),
            Campo("cliente_id", "Cliente", "ref", requerido=True, ref="clientes"),
            Campo("presupuesto_id", "Presupuesto", "ref", ref="presupuestos"),
            Campo("fecha_firma", "Fecha de firma", "fecha"),
            Campo("estado", "Estado", "opciones", requerido=True,
                  opciones=("pendiente", "firmado", "finalizado", "cancelado")),
        ),
        etiqueta=lambda r: r.titulo,
        busqueda=("titulo",),
        filtros=("estado", "cliente_id"),
        entidad="contrato",
    ),
    Recurso(
        "proveedores", m.Proveedor, "Proveedores", "proveedor", "Compras",
        campos=(
            _txt("nombre", "Nombre", requerido=True, max_len=150),
            _txt("nif", "NIF", max_len=20),
            Campo("email", "Email", "email", max_len=190),
            Campo("telefono", "Teléfono", "tel", max_len=30),
        ),
        etiqueta=lambda r: r.nombre,
        busqueda=("nombre", "nif", "email"),
        orden="nombre",
        entidad="proveedor",
        hijos=(Hijo("compras", "proveedor_id"),),
    ),
    Recurso(
        "compras", m.Compra, "Compras", "compra", "Compras",
        campos=(
            Campo("proveedor_id", "Proveedor", "ref", requerido=True, ref="proveedores"),
            Campo("fecha", "Fecha", "fecha", requerido=True),
            _txt("numero_factura_proveedor", "Nº factura proveedor", max_len=50),
            Campo("total", "Total", "decimal", ayuda="Se recalcula con las líneas"),
        ),
        etiqueta=lambda r: f"Compra {r.id} · {r.fecha}",
        busqueda=("numero_factura_proveedor",),
        filtros=("proveedor_id",),
        orden="-fecha",
        entidad="compra",
        hijos=(Hijo("compra_detalles", "compra_id"),),
    ),
    Recurso(
        "compra_detalles", m.CompraDetalle, "Líneas de compra", "línea", "Compras",
        campos=(
            Campo("compra_id", "Compra", "ref", requerido=True, ref="compras"),
            Campo("producto_id", "Producto", "ref", ref="productos"),
            _txt("descripcion", "Descripción", requerido=True, max_len=255),
            Campo("cantidad", "Cantidad", "decimal", requerido=True),
            Campo("precio_unitario", "Precio unitario", "decimal", requerido=True),
        ),
        etiqueta=lambda r: r.descripcion,
        busqueda=("descripcion",),
        filtros=("compra_id",),
        en_menu=False,
    ),
]

RECURSOS: dict[str, Recurso] = {r.nombre: r for r in _LISTA}
POR_ENTIDAD: dict[str, Recurso] = {r.entidad: r for r in _LISTA if r.entidad}
GRUPOS = ("Clientes", "Catálogo", "Ventas", "Compras")


def menu() -> list[tuple[str, list[Recurso]]]:
    return [(g, [r for r in _LISTA if r.grupo == g and r.en_menu]) for g in GRUPOS]
