"""Clase base de los agentes y contexto común que reciben."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .configuracion import Configuracion
from .schemas import NOMBRES, ResultadoAgente, Tarea, ahora

PROMPTS = Path(__file__).parent / "prompts"


@dataclass
class Contexto:
    """Lo que el orquestador comparte con cada agente."""

    config: Configuracion
    reloj: Callable[[], datetime] = field(default=ahora)

    def carpeta_trabajo(self, trabajo_id: str) -> Path:
        carpeta = self.config.expedientes_dir / trabajo_id
        carpeta.mkdir(parents=True, exist_ok=True)
        return carpeta


class Agente:
    """Interfaz común. Cada agente declara su ficha (objetivo, entradas, salidas...)
    y implementa `ejecutar`, que recibe la tarea y una copia del expediente
    (solo lectura) y devuelve un ResultadoAgente: lo que escribe en SUS secciones,
    las herramientas usadas, traspasos y acciones externas que pide confirmar.
    """

    nombre = ""
    objetivo = ""
    entradas: list[str] = []
    salidas: list[str] = []
    herramientas: list[str] = []
    limites: list[str] = []
    ejemplos: list[str] = []
    recibe_de: list[str] = []
    pasa_a: list[str] = []
    palabras_clave: list[str] = []
    implementado = False
    alternativa_manual = "Hacerlo a mano y anotarlo en el expediente."

    def __init__(self, contexto: Contexto):
        self.contexto = contexto
        self.config = contexto.config.agente(self.nombre)

    @property
    def titulo(self) -> str:
        return NOMBRES[self.nombre]

    @property
    def prompt(self) -> str:
        """Prompt de sistema del agente (prompts/<nombre>.md)."""
        return (PROMPTS / f"{self.nombre}.md").read_text(encoding="utf-8")

    def limite(self, clave: str, defecto=None):
        return self.contexto.config.limite(self.nombre, clave, defecto)

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:  # pragma: no cover - interfaz
        raise NotImplementedError

    def tras_accion(self, accion, ejecutada: bool, expediente: dict) -> dict:
        """Tras una acción confirmada (o rechazada), el agente puede actualizar SUS secciones."""
        return {}

    def ficha(self) -> dict:
        return {
            "nombre": self.titulo,
            "objetivo": self.objetivo,
            "entradas": self.entradas,
            "salidas": self.salidas,
            "herramientas": self.herramientas,
            "limites": self.limites,
            "ejemplos": self.ejemplos,
            "recibe_de": [NOMBRES[a] for a in self.recibe_de],
            "pasa_a": [NOMBRES[a] for a in self.pasa_a],
            "implementado": self.implementado,
        }
