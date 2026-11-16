"""Expediente compartido por trabajo: JSON (datos) + resumen .md (para leer).

Todos los agentes leen el expediente completo; cada uno escribe solo en sus
secciones (schemas.PROPIETARIOS). Vive en AGENTES_DATOS_DIR, fuera del repo.
"""

import copy
import json
from pathlib import Path

from .privacidad import enmascarar_datos
from .schemas import NOMBRES, PROPIETARIOS, ahora


class ConflictoPropiedad(PermissionError):
    """Un agente intentó escribir en una sección que pertenece a otro."""


class Expediente:
    def __init__(self, trabajo_id: str, carpeta: Path, datos: dict | None = None):
        self.trabajo_id = trabajo_id
        self.carpeta = Path(carpeta) / trabajo_id
        self.datos = datos or {
            "trabajo_id": trabajo_id,
            "creado": ahora().isoformat(),
            "actualizado": ahora().isoformat(),
            "secciones": {},
            "historial": [],
        }

    # --- Abrir y guardar ---

    @property
    def ruta_json(self) -> Path:
        return self.carpeta / "expediente.json"

    @property
    def ruta_md(self) -> Path:
        return self.carpeta / "resumen.md"

    @classmethod
    def abrir(cls, trabajo_id: str, carpeta: Path) -> "Expediente":
        ruta = Path(carpeta) / trabajo_id / "expediente.json"
        datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None
        return cls(trabajo_id, carpeta, datos)

    def guardar(self) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.ruta_json.write_text(json.dumps(self.datos, ensure_ascii=False, indent=2), encoding="utf-8")
        self.ruta_md.write_text(self.resumen_md(), encoding="utf-8")

    # --- Lectura y escritura con dueño ---

    def leer(self, seccion: str | None = None) -> dict:
        if seccion is None:
            return copy.deepcopy(self.datos["secciones"])
        return copy.deepcopy(self.datos["secciones"].get(seccion, {}))

    def escribir(self, agente: str, seccion: str, contenido: dict) -> None:
        dueno = PROPIETARIOS.get(seccion)
        if dueno is None:
            raise ConflictoPropiedad(f"La sección '{seccion}' no existe en el expediente.")
        if dueno != agente:
            raise ConflictoPropiedad(
                f"{NOMBRES.get(agente, agente)} no puede escribir en '{seccion}' (pertenece a {NOMBRES[dueno]})."
            )
        self.datos["secciones"].setdefault(seccion, {}).update(copy.deepcopy(contenido))
        self.datos["actualizado"] = ahora().isoformat()
        self.datos["historial"].append({"hora": ahora().isoformat(), "agente": agente, "seccion": seccion})

    # --- Resumen legible (con datos sensibles enmascarados) ---

    def resumen_md(self) -> str:
        lineas = [
            f"# Expediente {self.trabajo_id}",
            "",
            f"Creado: {self.datos['creado']} · Actualizado: {self.datos['actualizado']}",
            "",
        ]
        for seccion, contenido in self.datos["secciones"].items():
            dueno = NOMBRES.get(PROPIETARIOS.get(seccion, ""), "?")
            lineas += [f"## {seccion.replace('_', ' ').capitalize()} · {dueno}", ""]
            for clave, valor in enmascarar_datos(contenido).items():
                if isinstance(valor, (dict, list)):
                    valor = json.dumps(valor, ensure_ascii=False)
                lineas.append(f"- **{clave}**: {valor}")
            lineas.append("")
        return "\n".join(lineas)
