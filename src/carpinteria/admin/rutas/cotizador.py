"""/admin/cotizador: chat cotizador con precios. Solo rol admin.

La web pública ya no da precios (solo dudas generales). Este chat sí calcula: usa las
plantillas y precios de la BD del cotizador (`cotizador_carpinteria`, solo lectura) y,
si no está configurada o el mueble no tiene plantilla, el catálogo (data/catalogo.json).
El resultado es orientativo: el precio que se envía al cliente lo fija el taller en el
presupuesto en borrador.
"""

import json
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from ...asistente import AsistenteCarpinteria
from ..seguridad import leer_form, solo_admin

router = APIRouter()

MIN_MENSAJE, MAX_MENSAJE = 3, 1000
MAX_SOLICITUD = 1500  # texto que se lleva al presupuesto en borrador (va en la URL)


@lru_cache
def obtener_asistente() -> AsistenteCarpinteria:
    return AsistenteCarpinteria()


def _historial(texto: str) -> list[dict]:
    try:
        datos = json.loads(texto or "[]")
    except json.JSONDecodeError:
        return []
    return datos if isinstance(datos, list) else []


def enlace_borrador(mensaje: str, respuesta: str, total) -> str:
    """Formulario «Nuevo presupuesto» ya relleno: estado borrador, total y lo hablado en el chat."""
    try:
        importe = Decimal(str(total)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        importe = Decimal("0")
    solicitud = f"Pedido: {mensaje}\n\nCálculo del chat cotizador (orientativo):\n{respuesta}"[:MAX_SOLICITUD]
    parametros = {"estado": "borrador", "solicitud": solicitud}
    if importe > 0:
        parametros["total"] = str(importe)
    return "/admin/presupuestos/nuevo?" + urlencode(parametros)


@router.post("/cotizador")
def cotizar(sesion=Depends(solo_admin), form=Depends(leer_form),
            asistente: AsistenteCarpinteria = Depends(obtener_asistente)):
    mensaje = str(form.get("mensaje", "")).strip()
    if not MIN_MENSAJE <= len(mensaje) <= MAX_MENSAJE:
        raise HTTPException(400, f"Escribe entre {MIN_MENSAJE} y {MAX_MENSAJE} caracteres.")
    resultado = asistente.cotizar(mensaje, historial=_historial(str(form.get("historial", ""))))
    monedas = {c.get("moneda") for c in resultado["cotizaciones"] if c.get("moneda")}
    return JSONResponse({
        **resultado,
        "moneda": monedas.pop() if len(monedas) == 1 else "",
        "borrador": enlace_borrador(mensaje, resultado["respuesta"], resultado["total"]),
    }, headers={"Cache-Control": "no-store"})
