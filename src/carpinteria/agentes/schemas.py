"""Esquemas compartidos por todo el equipo de agentes (único sitio donde se definen).

- Traspaso (handoff): mensaje estructurado de un agente a otro.
- AccionExterna / SolicitudConfirmacion: todo lo que sale del taller pide un "sí" humano.
- Tarea / ResultadoAgente: lo que entra y sale de cada agente.
- Plan / ResultadoFinal: lo que el orquestador enseña y devuelve.
- PROPIETARIOS: qué agente es dueño de cada sección del expediente.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# Nombres internos de los 7 agentes, en el orden en que suele fluir un trabajo.
AGENTES = ("diseno", "presupuestos", "produccion", "inventario", "administrativo", "marketing", "publicidad")

# Nombres para mostrar en logs y documentación.
NOMBRES = {
    "usuario": "Usuario",
    "orquestador": "Orquestador",
    "diseno": "Diseño",
    "presupuestos": "Presupuestos",
    "produccion": "Producción",
    "inventario": "Inventario y compras",
    "administrativo": "Administrativo",
    "marketing": "Marketing",
    "publicidad": "Publicidad",
}

# Cada sección del expediente tiene un único dueño: solo él escribe en ella.
# Los demás la leen y, si ven un problema, se lo notifican al orquestador.
PROPIETARIOS = {
    "cliente": "presupuestos",
    "diseno": "diseno",
    "modelos_3d": "diseno",
    "presupuesto": "presupuestos",
    "seguimiento": "presupuestos",
    "despiece": "produccion",
    "materiales": "produccion",
    "inventario": "inventario",
    "compras": "inventario",
    "facturas": "administrativo",
    "marketing": "marketing",
    "publicidad": "publicidad",
    "estado": "orquestador",
}

TipoAccion = Literal[
    "enviar_email",       # presupuestos, recordatorios, campañas
    "hacer_pedido",       # pedido a proveedor
    "publicar",           # redes sociales, web
    "gastar_anuncios",    # Google Ads / Meta
    "emitir_factura",     # factura con validez fiscal
    "aprobar_traspaso",   # seguir a la siguiente fase (p. ej. pasar a producción)
]


def ahora() -> datetime:
    return datetime.now().replace(microsecond=0)


class Traspaso(BaseModel):
    """Handoff: lo que un agente entrega a otro cuando termina su parte."""

    trabajo_id: str
    de: str
    para: str
    motivo: str
    datos: dict[str, Any] = Field(default_factory=dict)
    pendientes: list[str] = Field(default_factory=list)
    requiere_aprobacion: bool = False
    creado: datetime = Field(default_factory=ahora)


class AccionExterna(BaseModel):
    """Acción con efectos fuera del sistema. Nunca se ejecuta sin confirmación humana."""

    tipo: TipoAccion
    agente: str
    descripcion: str          # qué se hará
    destinatario: str         # a quién (cliente, proveedor, plataforma...)
    datos: dict[str, Any] = Field(default_factory=dict)  # con qué datos


class SolicitudConfirmacion(BaseModel):
    trabajo_id: str
    accion: AccionExterna


class Tarea(BaseModel):
    """Encargo que el orquestador pasa a un agente."""

    trabajo_id: str
    peticion: str
    datos: dict[str, Any] = Field(default_factory=dict)
    origen: Traspaso | None = None  # traspaso que la originó, si lo hay


class UsoHerramienta(BaseModel):
    nombre: str
    resultado: str
    ok: bool = True


class ResultadoAgente(BaseModel):
    agente: str
    resumen: str
    escrituras: dict[str, dict[str, Any]] = Field(default_factory=dict)  # sección -> datos
    herramientas: list[UsoHerramienta] = Field(default_factory=list)
    traspasos: list[Traspaso] = Field(default_factory=list)
    acciones: list[AccionExterna] = Field(default_factory=list)
    incidencias: list[str] = Field(default_factory=list)  # problemas para el orquestador
    simulado: bool = False  # True en los esqueletos: resultado de ejemplo, no real


class PasoPlan(BaseModel):
    n: int
    agente: str
    objetivo: str
    estado: Literal["pendiente", "hecho", "omitido", "en espera", "bloqueado"] = "pendiente"


class Plan(BaseModel):
    trabajo_id: str
    flujo: str
    pasos: list[PasoPlan]


class ResultadoFinal(BaseModel):
    """Lo único que el orquestador devuelve al usuario."""

    trabajo_id: str
    estado: str
    resumen: str
    plan: Plan
    pendientes: list[str] = Field(default_factory=list)
    log: str | None = None
    expediente: str | None = None
