"""Registro de conversaciones en Markdown.

Un archivo por trabajo: <AGENTES_LOGS_DIR>/conversaciones/AAAA-MM-DD_<trabajo>.md,
con cabecera (trabajo, cliente, agentes, estado final) y una entrada por turno:

    ### 14:32 · Orquestador -> Presupuestos
    Mensaje...
    > Herramienta: generar_pdf -> OK (presupuesto-0042.pdf)

Todo pasa por privacidad.enmascarar antes de escribirse. Además se mantiene
<AGENTES_LOGS_DIR>/INDEX.md con la lista de conversaciones.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from .confirmacion import describir
from .privacidad import enmascarar, enmascarar_datos
from .schemas import NOMBRES, Plan, SolicitudConfirmacion, Traspaso, UsoHerramienta


def _nombre(quien: str) -> str:
    return NOMBRES.get(quien, quien)


def _cita(texto: str) -> str:
    return "\n".join("> " + linea if linea else ">" for linea in texto.splitlines())


class Registro:
    def __init__(self, trabajo_id: str, cliente: str, carpeta: Path, activo: bool = True,
                 nivel: str = "detallado", reloj=datetime.now):
        self.trabajo_id = trabajo_id
        self.cliente = enmascarar(cliente)
        self.carpeta = Path(carpeta)
        self.activo = activo
        self.detallado = nivel == "detallado"
        self.reloj = reloj
        self.inicio = reloj()
        self.agentes: list[str] = []
        self.estado = "en curso"
        self.entradas: list[str] = []

    @property
    def archivo(self) -> Path:
        return self.carpeta / "conversaciones" / f"{self.inicio:%Y-%m-%d}_{self.trabajo_id}.md"

    # --- Entradas ---

    def _hora(self) -> str:
        return f"{self.reloj():%H:%M}"

    def _anotar_agente(self, *quienes: str) -> None:
        for q in quienes:
            if q not in ("usuario", "orquestador") and q not in self.agentes:
                self.agentes.append(q)

    def turno(self, emisor: str, receptor: str, mensaje: str,
              herramientas: list[UsoHerramienta] | None = None) -> None:
        self._anotar_agente(emisor, receptor)
        bloque = [f"### {self._hora()} · {_nombre(emisor)} -> {_nombre(receptor)}", "", enmascarar(mensaje)]
        if herramientas:
            bloque.append("")
            for h in herramientas:
                bloque.append(f"> Herramienta: {h.nombre} -> {'OK' if h.ok else 'ERROR'} ({enmascarar(h.resultado)})")
        self._agregar(bloque)

    def plan(self, plan: Plan) -> None:
        filas = [f"{p.n}. **{_nombre(p.agente)}**: {p.objetivo}" for p in plan.pasos]
        self._agregar([f"### {self._hora()} · Orquestador -> Usuario", "",
                       f"**Plan** (flujo: {plan.flujo}), antes de ejecutar:", "", *filas])

    def traspaso(self, t: Traspaso) -> None:
        self._anotar_agente(t.de, t.para)
        bloque = [
            f"### {self._hora()} · {_nombre(t.de)} -> {_nombre(t.para)} (traspaso)",
            "",
            f"**Motivo:** {enmascarar(t.motivo)}",
            f"**Requiere aprobación:** {'sí' if t.requiere_aprobacion else 'no'}",
        ]
        if t.pendientes:
            bloque.append("**Pendientes:** " + "; ".join(enmascarar(p) for p in t.pendientes))
        if self.detallado and t.datos:
            bloque += ["", "```json", json.dumps(enmascarar_datos(t.datos), ensure_ascii=False, indent=2), "```"]
        self._agregar(bloque)

    def decision(self, texto: str) -> None:
        self._agregar([f"### {self._hora()} · Orquestador (decisión)", "", enmascarar(texto)])

    def confirmacion_pedida(self, s: SolicitudConfirmacion) -> None:
        self._agregar([f"### {self._hora()} · Orquestador -> Usuario (confirmación pedida)", "",
                       _cita(describir(s, ocultar=True))])

    def confirmacion_recibida(self, s: SolicitudConfirmacion, aprobada: bool) -> None:
        respuesta = "**Sí**, confirmado." if aprobada else "**No** confirmado: la acción no se ejecuta."
        self._agregar([f"### {self._hora()} · Usuario -> Orquestador (confirmación)", "",
                       f"{s.accion.tipo}: {respuesta}"])

    def cerrar(self, estado: str, resumen: str = "") -> None:
        self.estado = estado
        if resumen:
            self._agregar([f"### {self._hora()} · Orquestador -> Usuario (resultado final)", "", enmascarar(resumen)])
        else:
            self._escribir()

    # --- Archivo ---

    def _agregar(self, bloque: list[str]) -> None:
        self.entradas.append("\n".join(bloque))
        self._escribir()

    def cabecera(self) -> str:
        agentes = ", ".join(_nombre(a) for a in self.agentes) or "—"
        return "\n".join([
            f"# Conversación · {self.trabajo_id}",
            "",
            "| Campo | Valor |",
            "|---|---|",
            f"| Trabajo | {self.trabajo_id} |",
            f"| Cliente | {self.cliente} |",
            f"| Agentes implicados | {agentes} |",
            f"| Estado final | {self.estado} |",
            f"| Inicio | {self.inicio:%Y-%m-%d %H:%M} |",
            "",
            "---",
            "",
            "",
        ])

    def _escribir(self) -> None:
        if not self.activo:
            return
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.archivo.write_text(self.cabecera() + "\n\n".join(self.entradas) + "\n", encoding="utf-8")
        actualizar_indice(self.carpeta)


_CAMPO = re.compile(r"^\| (Trabajo|Cliente|Agentes implicados|Estado final|Inicio) \| (.*) \|$", re.M)


def leer_cabecera(ruta: Path) -> dict:
    return dict(_CAMPO.findall(ruta.read_text(encoding="utf-8")[:1500]))


def actualizar_indice(carpeta: Path) -> Path:
    carpeta = Path(carpeta)
    filas = []
    for ruta in sorted((carpeta / "conversaciones").glob("*.md"), reverse=True):
        c = leer_cabecera(ruta)
        filas.append(f"| {c.get('Inicio', '')} | [{c.get('Trabajo', ruta.stem)}](conversaciones/{ruta.name}) "
                     f"| {c.get('Cliente', '')} | {c.get('Agentes implicados', '')} | {c.get('Estado final', '')} |")
    indice = carpeta / "INDEX.md"
    indice.write_text("\n".join([
        "# Conversaciones de los agentes",
        "",
        "Generado automáticamente. Los datos sensibles aparecen enmascarados.",
        "",
        "| Inicio | Trabajo | Cliente | Agentes | Estado final |",
        "|---|---|---|---|---|",
        *filas,
        "",
    ]), encoding="utf-8")
    return indice


def buscar_conversacion(carpeta: Path, trabajo: str) -> Path | None:
    """Devuelve el .md más reciente cuyo nombre contiene `trabajo`."""
    candidatos = sorted((Path(carpeta) / "conversaciones").glob(f"*{trabajo}*.md"), reverse=True)
    return candidatos[0] if candidatos else None
