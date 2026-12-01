"""Agente de Diseño (funcional).

A partir de la petición (o de las medidas del cliente) define el mueble: medidas
completas con supuestos explícitos, componentes, 2-3 variantes, un plano SVG
(alzado + planta) y una ficha de producto .md que enlaza al modelo 3D de la web.
"""

import math
from pathlib import Path

from ..base import Agente
from ..medidas import interpretar
from ..schemas import ResultadoAgente, Tarea, Traspaso, UsoHerramienta

# Medidas por defecto de cada tipo y producto equivalente del catálogo (None = no está en catálogo).
DEFECTOS = {
    "armario": {"producto": "closet", "alto_m": 2.0, "fondo_m": 0.6, "modulo_m": 0.6},
    "librero": {"producto": "librero", "alto_m": 1.8, "fondo_m": 0.3, "modulo_m": 0.8},
    "cajonera": {"producto": None, "alto_m": 0.9, "fondo_m": 0.45, "modulo_m": 0.6},
    "mesa": {"producto": "mesa", "alto_m": 0.75, "fondo_m": 0.9, "modulo_m": None},
    "escritorio": {"producto": "mesa", "alto_m": 0.75, "fondo_m": 0.6, "modulo_m": None},
    "cama": {"producto": "cama", "alto_m": 0.45, "fondo_m": 2.0, "modulo_m": None},
    "puerta": {"producto": "puerta", "alto_m": 2.1, "fondo_m": 0.04, "modulo_m": None},
    "cocina": {"producto": None, "alto_m": 0.9, "fondo_m": 0.6, "modulo_m": 0.6},
}
ANCHO_POR_DEFECTO = {"armario": 1.8, "librero": 0.9, "cajonera": 0.6, "mesa": 1.6, "escritorio": 1.2,
                     "cama": 1.4, "puerta": 0.8, "cocina": 2.4}
CON_PUERTAS = {"armario", "librero", "cocina"}
GROSOR = 0.018  # tablero de 18 mm

# Modelos 3D publicados en la sección Proyectos de la web (static/proyectos/<carpeta>/modelo.glb).
WEB_PROYECTOS = Path(__file__).resolve().parents[2] / "web" / "static" / "proyectos"
MODELO_REFERENCIA = {"armario": "armario", "cocina": "cocina-isla", "librero": "librero"}


def _mm(m: float) -> int:
    return int(round(m * 1000))


class AgenteDiseno(Agente):
    nombre = "diseno"
    implementado = True
    objetivo = ("Convertir las medidas y deseos del cliente en un diseño concreto: medidas completas, "
                "componentes, variantes, plano y ficha de producto enlazada a su modelo 3D.")
    entradas = ["Petición del cliente en texto (tipo de mueble, medidas, puertas, material)",
                "Expediente del trabajo (lectura)"]
    salidas = ["Sección `diseno`: medidas, supuestos, componentes, variantes",
               "Sección `modelos_3d`: enlace al modelo de la web y plano SVG",
               "Archivos: plano-frontal.svg y ficha-producto.md en el expediente",
               "Traspaso a Presupuestos"]
    herramientas = ["interpretar_medidas", "generar_variantes", "generar_plano_svg", "generar_ficha_producto",
                    "buscar_modelo_3d", "TODO: generar_modelo_blender (scripts/blender)"]
    limites = ["No promete plazos ni precios (eso es de Presupuestos).",
               "No publica fichas en la web ni en el catálogo sin aprobación.",
               "No inventa medidas: todo valor por defecto se anota como supuesto a confirmar.",
               "No escribe en secciones de otros agentes."]
    ejemplos = ["Armario de 2,4 m con 3 puertas", "Librero de cedro de 1.8 m de alto por 0.9 m de ancho",
                "Tres variantes de un escritorio de 1,2 m", "Ficha de producto del armario con su modelo 3D"]
    recibe_de = ["presupuestos", "marketing"]
    pasa_a = ["presupuestos", "produccion"]
    palabras_clave = ["diseno", "disenar", "plano", "render", "modelo 3d", "variante", "ficha", "boceto", "medidas"]
    alternativa_manual = "Dibujar el plano a mano o en Blender y anotar las medidas en el expediente."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        pedido = interpretar(tarea.peticion)
        tipo = pedido["tipo"]
        if tipo is None:
            return ResultadoAgente(agente=self.nombre, resumen="No pude identificar el tipo de mueble.",
                                   incidencias=["Falta el tipo de mueble (armario, librero, mesa...)."],
                                   herramientas=[UsoHerramienta(nombre="interpretar_medidas", ok=False,
                                                                resultado="sin tipo de mueble")])
        defecto = DEFECTOS[tipo]
        supuestos: list[str] = []
        medidas = {}
        for eje, nombre in (("ancho_m", "ancho"), ("alto_m", "alto"), ("fondo_m", "fondo")):
            valor = pedido[eje]
            if valor is None:
                valor = defecto.get(eje) or ANCHO_POR_DEFECTO[tipo]
                supuestos.append(f"{nombre.capitalize()} de {_mm(valor)} mm (estándar, a confirmar)")
            medidas[eje] = valor

        incidencias = []
        if medidas["ancho_m"] > self.limite("ancho_max_m", 6.0) or medidas["alto_m"] > self.limite("alto_max_m", 3.0):
            incidencias.append("Las medidas superan el máximo configurado; revisar con el cliente.")

        puertas = pedido["puertas"]
        if tipo in CON_PUERTAS and puertas is None:
            puertas = max(1, math.ceil(medidas["ancho_m"] / defecto["modulo_m"]))
            supuestos.append(f"{puertas} puertas (una por módulo de ~{_mm(defecto['modulo_m'])} mm)")
        puertas = puertas or 0
        if puertas:
            ancho_puerta = medidas["ancho_m"] / puertas
            if ancho_puerta > 0.9:
                incidencias.append(f"Puertas de {_mm(ancho_puerta)} mm: demasiado anchas para batientes; "
                                   "conviene más puertas o correderas.")
            if ancho_puerta < 0.3:
                incidencias.append(f"Puertas de {_mm(ancho_puerta)} mm: demasiado estrechas.")
        material = pedido["material"]
        if material is None:
            supuestos.append("Material sin indicar: se propone melamina/MDF de 18 mm (a confirmar)")

        componentes = self._componentes(tipo, medidas, puertas)
        variantes = self._variantes(tipo, medidas, puertas, pedido["correderas"])
        carpeta = self.contexto.carpeta_trabajo(tarea.trabajo_id)
        plano = self._plano_svg(carpeta / "plano-frontal.svg", tipo, medidas, puertas)
        modelo = self._modelo_3d(tipo)
        ficha = self._ficha(carpeta / "ficha-producto.md", tipo, medidas, puertas, material, variantes, supuestos, modelo)

        datos_diseno = {
            "tipo": tipo, "producto_catalogo": defecto["producto"], "material": material,
            **medidas, "puertas": puertas, "cajones": pedido["cajones"] or 0, "correderas": pedido["correderas"],
            "supuestos": supuestos, "componentes": componentes, "variantes": variantes,
            "plano": plano.name, "ficha": ficha.name,
        }
        herramientas = [
            UsoHerramienta(nombre="interpretar_medidas",
                           resultado=f"{tipo} {_mm(medidas['ancho_m'])}×{_mm(medidas['alto_m'])}×"
                                     f"{_mm(medidas['fondo_m'])} mm, {puertas} puertas"),
            UsoHerramienta(nombre="generar_variantes", resultado=f"{len(variantes)} variantes"),
            UsoHerramienta(nombre="generar_plano_svg", resultado=plano.name),
            UsoHerramienta(nombre="generar_ficha_producto", resultado=ficha.name),
            UsoHerramienta(nombre="buscar_modelo_3d", ok=modelo["referencia"] is not None,
                           resultado=modelo["referencia"] or "sin modelo de referencia en la web"),
        ]
        resumen = (f"Diseño de {tipo} de {_mm(medidas['ancho_m'])} × {_mm(medidas['alto_m'])} × "
                   f"{_mm(medidas['fondo_m'])} mm" + (f" con {puertas} puertas" if puertas else "") +
                   f"; {len(variantes)} variantes, plano y ficha listos.")
        if supuestos:
            resumen += " Supuestos a confirmar: " + "; ".join(supuestos) + "."

        traspasos = []
        if not incidencias:
            traspasos.append(Traspaso(
                trabajo_id=tarea.trabajo_id, de=self.nombre, para="presupuestos",
                motivo="Diseño listo para presupuestar",
                datos={k: datos_diseno[k] for k in ("tipo", "producto_catalogo", "material", "ancho_m", "alto_m",
                                                    "fondo_m", "puertas", "correderas")}
                      | {"variantes": [v["nombre"] for v in variantes], "plano": plano.name,
                         "modelo_3d": modelo["referencia"]},
                pendientes=supuestos,
            ))
        return ResultadoAgente(
            agente=self.nombre, resumen=resumen, herramientas=herramientas, traspasos=traspasos,
            incidencias=incidencias,
            escrituras={"diseno": datos_diseno, "modelos_3d": modelo | {"plano_svg": plano.name}},
        )

    # ------------------------------------------------------------------ herramientas

    @staticmethod
    def _componentes(tipo: str, m: dict, puertas: int) -> list[dict]:
        ancho, alto, fondo = (_mm(m[k]) for k in ("ancho_m", "alto_m", "fondo_m"))
        g = _mm(GROSOR)
        if tipo in ("mesa", "escritorio", "cama", "puerta"):
            return [{"pieza": "Cuerpo principal", "cantidad": 1, "medidas_mm": [ancho, fondo, alto]}]
        piezas = [
            {"pieza": "Lateral", "cantidad": 2, "medidas_mm": [alto, fondo]},
            {"pieza": "Techo y base", "cantidad": 2, "medidas_mm": [ancho - 2 * g, fondo]},
            {"pieza": "Trasera (6 mm)", "cantidad": 1, "medidas_mm": [ancho, alto]},
        ]
        if puertas > 1:
            piezas.append({"pieza": "División", "cantidad": puertas - 1, "medidas_mm": [alto - 2 * g, fondo - 20]})
        if puertas:
            piezas.append({"pieza": "Puerta", "cantidad": puertas, "medidas_mm": [round(ancho / puertas) - 3, alto - 4]})
            piezas.append({"pieza": "Repisa", "cantidad": puertas, "medidas_mm": [round(ancho / puertas) - 2 * g, fondo - 20]})
        return piezas

    def _variantes(self, tipo: str, m: dict, puertas: int, correderas: bool) -> list[dict]:
        base = {"id": "A", "nombre": "A · Como lo pidió el cliente",
                "detalle": f"{puertas} puertas {'correderas' if correderas else 'batientes'}" if puertas else "Diseño base"}
        variantes = [base]
        if tipo in CON_PUERTAS and puertas:
            n = 3 if m["ancho_m"] > 1.8 else 2
            if correderas:
                variantes.append({"id": "B", "nombre": "B · Puertas batientes",
                                  "detalle": f"{max(puertas, 2)} puertas batientes con bisagra cazoleta y freno"})
            else:
                variantes.append({"id": "B", "nombre": "B · Puertas correderas",
                                  "detalle": f"{n} puertas correderas con perfil superior, ahorra espacio de apertura"})
            variantes.append({"id": "C", "nombre": "C · Con cajonera interior",
                              "detalle": "Un módulo con 3 cajones sobre correderas telescópicas"})
        else:
            variantes.append({"id": "B", "nombre": "B · Madera maciza",
                              "detalle": "Misma forma en roble o cedro en lugar de tablero"})
        return variantes[: int(self.limite("variantes", 3))]

    @staticmethod
    def _plano_svg(ruta: Path, tipo: str, m: dict, puertas: int) -> Path:
        ancho, alto, fondo = (_mm(m[k]) for k in ("ancho_m", "alto_m", "fondo_m"))
        escala = min(520 / ancho, 360 / alto)
        w, h, d = ancho * escala, alto * escala, fondo * escala
        x0, y0 = 80, 60
        partes = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(x0 + w + 260)}" height="{int(y0 + h + 140)}" '
            'font-family="Helvetica, Arial, sans-serif" font-size="12">',
            '<rect width="100%" height="100%" fill="#fff"/>',
            f'<text x="{x0}" y="30" font-size="14" font-weight="bold">Alzado frontal · {tipo} {ancho} × {alto} mm</text>',
            f'<rect x="{x0}" y="{y0}" width="{w:.1f}" height="{h:.1f}" fill="none" stroke="#111" stroke-width="2"/>',
        ]
        for i in range(1, puertas):
            x = x0 + w * i / puertas
            partes.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0 + h:.1f}" stroke="#111"/>')
        for i in range(puertas):
            xt = x0 + w * (i + 1) / puertas - 10
            partes.append(f'<line x1="{xt:.1f}" y1="{y0 + h / 2 - 15:.1f}" x2="{xt:.1f}" y2="{y0 + h / 2 + 15:.1f}" '
                          'stroke="#111" stroke-width="3"/>')
        yc = y0 + h + 30
        partes += [
            f'<line x1="{x0}" y1="{yc}" x2="{x0 + w:.1f}" y2="{yc}" stroke="#c8914f"/>',
            f'<text x="{x0 + w / 2:.1f}" y="{yc + 18}" text-anchor="middle">{ancho} mm</text>',
            f'<line x1="{x0 - 30}" y1="{y0}" x2="{x0 - 30}" y2="{y0 + h:.1f}" stroke="#c8914f"/>',
            f'<text x="{x0 - 36}" y="{y0 + h / 2:.1f}" text-anchor="middle" '
            f'transform="rotate(-90 {x0 - 36} {y0 + h / 2:.1f})">{alto} mm</text>',
        ]
        xp = x0 + w + 60
        partes += [
            f'<text x="{xp}" y="{y0 - 10}" font-weight="bold">Planta</text>',
            f'<rect x="{xp}" y="{y0}" width="{min(w, 180):.1f}" height="{d * min(w, 180) / w:.1f}" '
            'fill="none" stroke="#111" stroke-width="2"/>',
            f'<text x="{xp}" y="{y0 + d * min(w, 180) / w + 18:.1f}">fondo {fondo} mm</text>',
            f'<text x="{x0}" y="{yc + 50}" fill="#666">Plano orientativo generado por el agente de Diseño. '
            'Medidas a confirmar en obra.</text>',
            "</svg>",
        ]
        ruta.write_text("\n".join(partes), encoding="utf-8")
        return ruta

    @staticmethod
    def _modelo_3d(tipo: str) -> dict:
        carpeta = MODELO_REFERENCIA.get(tipo)
        existe = carpeta is not None and (WEB_PROYECTOS / carpeta / "modelo.glb").exists()
        return {
            "referencia": f"/static/proyectos/{carpeta}/modelo.glb" if existe else None,
            "pagina": "/#proyectos" if existe else None,
            "modelo_cliente": "TODO: generar el .blend/.glb con las medidas del cliente (scripts/blender)",
        }

    @staticmethod
    def _ficha(ruta: Path, tipo: str, m: dict, puertas: int, material, variantes, supuestos, modelo) -> Path:
        lineas = [
            f"# Ficha de producto · {tipo.capitalize()} a medida",
            "",
            f"- **Medidas:** {_mm(m['ancho_m'])} × {_mm(m['alto_m'])} × {_mm(m['fondo_m'])} mm (ancho × alto × fondo)",
            f"- **Puertas:** {puertas}" if puertas else "- **Puertas:** —",
            f"- **Material:** {material or 'melamina/MDF 18 mm (propuesto)'}",
            "- **Plano:** plano-frontal.svg",
        ]
        if modelo["referencia"]:
            lineas.append(f"- **Modelo 3D de referencia:** [{modelo['referencia']}]({modelo['referencia']}) "
                          f"· ver en la web: [{modelo['pagina']}]({modelo['pagina']})")
        lineas += ["", "## Variantes", ""] + [f"- **{v['nombre']}**: {v['detalle']}" for v in variantes]
        if supuestos:
            lineas += ["", "## Supuestos a confirmar", ""] + [f"- {s}" for s in supuestos]
        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        return ruta
