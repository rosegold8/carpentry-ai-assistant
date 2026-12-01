"""Lee agents.config.yaml y las rutas de datos privados (variables de entorno)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

RAIZ = Path(__file__).resolve().parents[3]


def _ruta(variable: str, defecto: str) -> Path:
    ruta = Path(os.getenv(variable) or defecto)
    return ruta if ruta.is_absolute() else RAIZ / ruta


def _bool(valor, defecto: bool) -> bool:
    if valor is None:
        return defecto
    return str(valor).strip().lower() in ("1", "true", "yes", "si", "sí")


@dataclass
class Configuracion:
    orquestador: dict = field(default_factory=dict)
    registro: dict = field(default_factory=dict)
    agentes: dict = field(default_factory=dict)
    # Fuera del repo (en .gitignore): logs y expedientes con datos de clientes.
    logs_dir: Path = field(default_factory=lambda: _ruta("AGENTES_LOGS_DIR", "logs"))
    datos_dir: Path = field(default_factory=lambda: _ruta("AGENTES_DATOS_DIR", "datos_privados"))

    @property
    def expedientes_dir(self) -> Path:
        return self.datos_dir / "expedientes"

    @property
    def bandeja_salida(self) -> Path:
        return self.datos_dir / "bandeja_salida"

    @property
    def log_activo(self) -> bool:
        return _bool(os.getenv("AGENTES_LOG_ACTIVO"), _bool(self.registro.get("activo"), True))

    @property
    def log_nivel(self) -> str:
        return os.getenv("AGENTES_LOG_NIVEL", self.registro.get("nivel", "detallado"))

    def agente(self, nombre: str) -> dict:
        return self.agentes.get(nombre, {})

    def activo(self, nombre: str) -> bool:
        return bool(self.agente(nombre).get("activo", False))

    def limite(self, nombre: str, clave: str, defecto=None):
        return self.agente(nombre).get("limites", {}).get(clave, defecto)

    def tope(self, clave: str, defecto: int) -> int:
        return int(self.orquestador.get(clave, defecto))


def cargar_configuracion(ruta: str | Path | None = None, **cambios) -> Configuracion:
    """Carga el YAML (AGENTES_CONFIG o agents.config.yaml en la raíz). `cambios` sobreescribe campos (tests)."""
    ruta = Path(ruta or os.getenv("AGENTES_CONFIG") or RAIZ / "agents.config.yaml")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    config = Configuracion(
        orquestador=datos.get("orquestador", {}),
        registro=datos.get("registro", {}),
        agentes=datos.get("agentes", {}),
    )
    for clave, valor in cambios.items():
        setattr(config, clave, valor)
    return config
