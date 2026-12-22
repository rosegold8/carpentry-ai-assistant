"""Formulario público de cotización: cada envío crea un presupuesto en «borrador».

La web no calcula precios. El cliente cuenta qué mueble quiere, la solicitud aparece
en el panel /admin como borrador y el taller pone el precio y lo envía por WhatsApp.
"""

import time
from collections import defaultdict, deque
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .admin import modelos as m
from .admin import repositorio as repo
from .admin.recursos import RECURSOS
from .admin.seguridad import ip_cliente
from .db import get_db
from .whatsapp import telefono_whatsapp

router = APIRouter()

# Límite sencillo contra envíos masivos: N solicitudes por IP y hora (por proceso).
MAX_POR_HORA = 5
_envios: dict[str, deque] = defaultdict(deque)


TIPOS_MUEBLE = ("Cocina", "Clóset", "Mueble de TV", "Puerta", "Mesa", "Cama o cabecero",
                "Wall panel", "Pisos o laminados", "Otro")
ZONAS = ("Caracas", "Los Teques", "Altos Mirandinos", "Otra")
HORARIO = "lunes a sábado de 8:00 a 18:00"
CORREO_NEGOCIO = "decojerry21@gmail.com"


class Solicitud(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=150)
    telefono: str = Field(..., min_length=7, max_length=30, description="WhatsApp del cliente")
    email: str | None = Field(None, max_length=190)
    tipo_mueble: Literal[TIPOS_MUEBLE] | None = Field(None, description="Tipo de mueble (lista)")
    zona: Literal[ZONAS] | None = Field(None, description="Zona de la obra (lista)")
    zona_detalle: str | None = Field(None, max_length=100, examples=["Chacao"])
    mueble: str = Field(..., min_length=3, max_length=1000,
                        examples=["Un closet de 2 puertas con gavetas para el cuarto principal"])
    medidas: str | None = Field(None, max_length=200, examples=["2,40 m de ancho x 2 m de alto"])
    ancho_cm: float | None = Field(None, gt=0, le=2000)
    alto_cm: float | None = Field(None, gt=0, le=2000)
    fondo_cm: float | None = Field(None, gt=0, le=2000)
    material: str | None = Field(None, max_length=100, examples=["Cedro o lo que me recomienden"])
    fecha_deseada: date | None = Field(None, description="Para cuándo lo necesita el cliente")
    # Campo trampa: invisible para personas. Si llega con texto, es un bot.
    empresa: str | None = Field(None, max_length=200)

    @field_validator("nombre", "telefono", "zona_detalle", "mueble", "medidas", "material", mode="before")
    @classmethod
    def _limpiar(cls, valor):
        return valor.strip() if isinstance(valor, str) else valor

    @field_validator("email", "tipo_mueble", "zona", "zona_detalle", "medidas", "material",
                     "ancho_cm", "alto_cm", "fondo_cm", "fecha_deseada", mode="before")
    @classmethod
    def _vacio_es_none(cls, valor):
        return None if isinstance(valor, str) and not valor.strip() else valor

    @field_validator("email")
    @classmethod
    def _email(cls, valor: str | None) -> str | None:
        if valor is not None and not repo.EMAIL.match(valor.strip()):
            raise ValueError("Email no válido")
        return valor.strip() if valor else None

    @field_validator("fecha_deseada")
    @classmethod
    def _fecha(cls, valor: date | None) -> date | None:
        if valor is not None and valor < date.today():
            raise ValueError("La fecha no puede ser anterior a hoy")
        return valor

    @field_validator("telefono")
    @classmethod
    def _telefono(cls, valor: str) -> str:
        numero = telefono_whatsapp(valor)
        if numero is None:
            raise ValueError("Escribe un teléfono válido, por ejemplo 0414 123 4567")
        return f"+{numero}"


class SolicitudRecibida(BaseModel):
    numero: str
    mensaje: str


def _cm(valor: float) -> str:
    return f"{valor:g}".replace(".", ",")


def zona_texto(datos: Solicitud) -> str | None:
    partes = [p for p in (datos.zona, datos.zona_detalle) if p]
    return " · ".join(partes)[:100] or None


def texto_solicitud(datos: Solicitud) -> str:
    lineas = []
    if datos.tipo_mueble:
        lineas.append(f"Tipo: {datos.tipo_mueble}")
    lineas.append(f"Mueble: {datos.mueble}")
    dims = [(n, v) for n, v in (("ancho", datos.ancho_cm), ("alto", datos.alto_cm),
                                ("fondo", datos.fondo_cm)) if v]
    if dims:
        lineas.append("Medidas: " + " × ".join(f"{_cm(v)} cm {n}" for n, v in dims))
    if datos.medidas:
        lineas.append(f"Medidas (texto): {datos.medidas}")
    if datos.material:
        lineas.append(f"Material: {datos.material}")
    if zona := zona_texto(datos):
        lineas.append(f"Zona: {zona}")
    if datos.fecha_deseada:
        lineas.append(f"Lo necesita para: {datos.fecha_deseada:%d/%m/%Y}")
    lineas.append(f"Enviada desde la web el {date.today():%d/%m/%Y}.")
    return "\n".join(lineas)


def _limite(ip: str) -> None:
    ahora, cola = time.monotonic(), _envios[ip]
    while cola and ahora - cola[0] > 3600:
        cola.popleft()
    if len(cola) >= MAX_POR_HORA:
        raise HTTPException(429, "Has enviado varias solicitudes seguidas. Escríbenos por WhatsApp o inténtalo más tarde.")
    cola.append(ahora)


def _cliente(db, datos: Solicitud) -> m.Cliente:
    """Reutiliza el cliente si ya existe con ese teléfono; si no, lo crea."""
    cliente = db.scalars(select(m.Cliente).where(m.Cliente.telefono == datos.telefono)
                         .order_by(m.Cliente.id).limit(1)).first()
    if cliente is not None:
        cambios = {}
        if datos.email and not cliente.email:
            cambios["email"] = datos.email
        if zona_texto(datos) and not cliente.ciudad:
            cambios["ciudad"] = zona_texto(datos)
        if cambios:
            for campo, valor in cambios.items():
                setattr(cliente, campo, valor)
            db.commit()
        return cliente
    return repo.guardar(db, RECURSOS["clientes"], None, {
        "nombre": datos.nombre, "telefono": datos.telefono,
        "email": datos.email, "ciudad": zona_texto(datos),
        "notas": "Cliente creado desde el formulario de la web.",
    })


@router.post("/solicitudes", response_model=SolicitudRecibida, status_code=201)
def crear_solicitud(datos: Solicitud, request: Request, db=Depends(get_db)):
    """Recibe una solicitud de cotización y la guarda como presupuesto en borrador (sin precio)."""
    if datos.empresa:  # bot: respondemos como si nada para no darle pistas
        return {"numero": "P-0000-0000", "mensaje": "Solicitud recibida."}
    _limite(ip_cliente(request))
    try:
        cliente = _cliente(db, datos)
        rec = RECURSOS["presupuestos"]
        valores = {"cliente_id": cliente.id, "fecha": date.today(), "estado": "borrador",
                   "solicitud": texto_solicitud(datos)}
        try:
            presupuesto = repo.guardar(db, rec, None, dict(valores))
        except repo.ErrorGuardado:  # otro envío tomó el mismo número a la vez: reintentamos una vez
            presupuesto = repo.guardar(db, rec, None, dict(valores))
    except (SQLAlchemyError, repo.ErrorGuardado) as error:
        raise HTTPException(503, "No pudimos guardar tu solicitud. Inténtalo en unos minutos "
                                 "o escríbenos por WhatsApp.") from error
    return {
        "numero": presupuesto.numero,
        "mensaje": (f"¡Gracias, {datos.nombre.split()[0]}! Recibimos tu solicitud {presupuesto.numero}. "
                    f"Te escribiremos por WhatsApp con el presupuesto, de {HORARIO}. "
                    f"Si prefieres, también puedes escribirnos a {CORREO_NEGOCIO}."),
    }
