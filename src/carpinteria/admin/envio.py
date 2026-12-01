"""Mensaje de WhatsApp con el presupuesto, listo para que el taller lo revise y lo envíe."""

from sqlalchemy import select

from ..catalogo import cargar_catalogo
from ..whatsapp import enlace_whatsapp, telefono_whatsapp
from . import modelos as m
from .plantillas import fecha, numero


def _cantidad(valor) -> str:
    texto = numero(valor)
    return texto[:-3] if texto.endswith(",00") else texto


def mensaje_presupuesto(presupuesto: m.Presupuesto, cliente: m.Cliente, lineas: list) -> str:
    moneda = cargar_catalogo().get("negocio", {}).get("moneda", "USD")
    nombre = (cliente.nombre or "").split()[0] if cliente.nombre else ""
    partes = [f"Hola{' ' + nombre if nombre else ''}, le escribimos de DecoJerry.",
              f"Este es su presupuesto {presupuesto.numero}:", ""]
    for linea in lineas:
        partes.append(f"• {linea.descripcion}: {_cantidad(linea.cantidad)} x "
                      f"{numero(linea.precio_unitario)} {moneda}")
    if lineas:
        partes.append("")
    partes.append(f"Total: {numero(presupuesto.total)} {moneda}")
    if presupuesto.valido_hasta:
        partes.append(f"Válido hasta el {fecha(presupuesto.valido_hasta)}.")
    partes += ["", "Si quiere ajustar algo o confirmarlo, responda a este mensaje. ¡Gracias!"]
    return "\n".join(partes)


def datos_whatsapp(db, presupuesto: m.Presupuesto) -> dict:
    """Lo que necesita la ficha del presupuesto para el botón «Enviar por WhatsApp».

    `motivo` explica por qué el botón está desactivado (sin precio o sin teléfono).
    """
    cliente = db.get(m.Cliente, presupuesto.cliente_id)
    lineas = db.scalars(select(m.PresupuestoDetalle)
                        .where(m.PresupuestoDetalle.presupuesto_id == presupuesto.id)
                        .order_by(m.PresupuestoDetalle.id)).all()
    motivo = None
    if not presupuesto.total or presupuesto.total <= 0:
        motivo = "Pon el precio (añade líneas o el total) antes de enviarlo."
    elif cliente is None or telefono_whatsapp(cliente.telefono) is None:
        motivo = "El cliente no tiene un teléfono válido para WhatsApp."
    mensaje = mensaje_presupuesto(presupuesto, cliente, lineas) if cliente else ""
    return {"url": None if motivo else enlace_whatsapp(cliente.telefono, mensaje),
            "motivo": motivo, "mensaje": mensaje}
