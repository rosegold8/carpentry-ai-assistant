"""Formulario público de cotización: cada envío crea un presupuesto en «borrador».

La web no calcula precios. El cliente cuenta qué mueble quiere, la solicitud aparece
en el panel /admin como borrador y el taller pone el precio y lo envía por WhatsApp.
"""

import time
from collections import defaultdict, deque
from datetime import date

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


class Solicitud(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=150)
    telefono: str = Field(..., min_length=7, max_length=30, description="WhatsApp del cliente")
    email: str | None = Field(None, max_length=190)
    zona: str | None = Field(None, max_length=100, examples=["Chacao"])
    mueble: str = Field(..., min_length=3, max_length=1000,
                        examples=["Un closet de 2 puertas con gavetas para el cuarto principal"])
    medidas: str | None = Field(None, max_length=200, examples=["2,40 m de ancho x 2 m de alto"])
    material: str | None = Field(None, max_length=100, examples=["Cedro o lo que me recomienden"])
    # Campo trampa: invisible para personas. Si llega con texto, es un bot.
    empresa: str | None = Field(None, max_length=200)

    @field_validator("nombre", "telefono", "zona", "mueble", "medidas", "material", mode="before")
    @classmethod
    def _limpiar(cls, valor):
        return valor.strip() if isinstance(valor, str) else valor

    @field_validator("email", "zona", "medidas", "material", mode="before")
    @classmethod
    def _vacio_es_none(cls, valor):
        return None if isinstance(valor, str) and not valor.strip() else valor

    @field_validator("email")
    @classmethod
    def _email(cls, valor: str | None) -> str | None:
        if valor is not None and not repo.EMAIL.match(valor.strip()):
            raise ValueError("Email no válido")
        return valor.strip() if valor else None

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


def texto_solicitud(datos: Solicitud) -> str:
    lineas = [f"Mueble: {datos.mueble}"]
    if datos.medidas:
        lineas.append(f"Medidas: {datos.medidas}")
    if datos.material:
        lineas.append(f"Material: {datos.material}")
    if datos.zona:
        lineas.append(f"Zona: {datos.zona}")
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
        if datos.zona and not cliente.ciudad:
            cambios["ciudad"] = datos.zona
        if cambios:
            for campo, valor in cambios.items():
                setattr(cliente, campo, valor)
            db.commit()
        return cliente
    return repo.guardar(db, RECURSOS["clientes"], None, {
        "nombre": datos.nombre, "telefono": datos.telefono,
        "email": datos.email, "ciudad": datos.zona,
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
                    "Te escribiremos por WhatsApp con el presupuesto."),
    }
