"""/admin: indicadores del negocio."""

from datetime import date
from decimal import Decimal

from fastapi import Depends, Request
from sqlalchemy import func, select

from ...catalogo import cargar_catalogo
from ...cotizador import db as db_cotizador
from ...db import get_db
from ...rag import busqueda  # el módulo, no sus funciones: rag y admin se importan entre sí
from .. import modelos as m
from ..recursos import RECURSOS
from ..repositorio import etiquetas_ref
from ..seguridad import cualquiera
from ..plantillas import render

STOCK_BAJO_M2 = 15  # por debajo se avisa de reponer el material


def indicadores(db, hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    inicio, fin = date(hoy.year, 1, 1), date(hoy.year, 12, 31)
    abiertos = db.execute(select(func.count(), func.coalesce(func.sum(m.Presupuesto.total), 0))
                          .where(m.Presupuesto.estado.in_(("borrador", "enviado")))).one()
    facturado = db.scalar(select(func.coalesce(func.sum(m.Factura.total), 0))
                          .where(m.Factura.estado != "anulada", m.Factura.fecha.between(inicio, fin)))
    pendiente = db.execute(select(func.count(), func.coalesce(func.sum(m.Factura.total), 0))
                           .where(m.Factura.estado == "emitida")).one()
    return {
        "anio": hoy.year,
        "borradores": db.scalar(select(func.count()).select_from(m.Presupuesto)
                                .where(m.Presupuesto.estado == "borrador")),
        "clientes": db.scalar(select(func.count()).select_from(m.Cliente)),
        "presupuestos_abiertos": abiertos[0],
        "importe_abierto": Decimal(abiertos[1]),
        "facturado_anio": Decimal(facturado),
        "facturas_pendientes": pendiente[0],
        "importe_pendiente": Decimal(pendiente[1]),
    }


def stock_catalogo() -> list[dict]:
    materiales = cargar_catalogo().get("materiales", {})
    maximo = max((d["stock_m2"] for d in materiales.values()), default=1) or 1
    return sorted(({"nombre": n, "stock_m2": d["stock_m2"], "precio_m2": d["precio_m2"],
                    "pct": round(100 * d["stock_m2"] / maximo), "bajo": d["stock_m2"] < STOCK_BAJO_M2}
                   for n, d in materiales.items()), key=lambda x: x["stock_m2"])


def panel(request: Request, sesion=Depends(cualquiera), db=Depends(get_db)):
    rec_p, rec_f = RECURSOS["presupuestos"], RECURSOS["facturas"]
    presupuestos = db.scalars(select(m.Presupuesto).order_by(m.Presupuesto.fecha.desc(),
                                                             m.Presupuesto.id.desc()).limit(6)).all()
    facturas = db.scalars(select(m.Factura).where(m.Factura.estado == "emitida")
                          .order_by(m.Factura.fecha).limit(6)).all()
    return render(request, "panel.html", sesion, datos=indicadores(db), stock=stock_catalogo(),
                  rag=busqueda.estadisticas(db), cotizador_activo=db_cotizador.configurado(),
                  presupuestos=presupuestos, refs_p=etiquetas_ref(db, rec_p, presupuestos),
                  facturas=facturas, refs_f=etiquetas_ref(db, rec_f, facturas))
