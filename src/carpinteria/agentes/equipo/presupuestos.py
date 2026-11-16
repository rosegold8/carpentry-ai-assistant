"""Agente de Presupuestos y pedidos (funcional).

- Modo presupuesto: toma el diseño (traspaso de Diseño o la propia petición),
  calcula el precio con herramientas.calcular_precio (catálogo real, sin cifras
  inventadas), genera el PDF y pide confirmar el envío al cliente. Después
  propone pasar a Producción, que requiere aprobación (cliente acepta + anticipo).
- Modo seguimiento: revisa los presupuestos enviados sin respuesta; prepara
  recordatorios y pasa a Marketing los más antiguos.
"""

import json
import re
import textwrap
from datetime import date, timedelta

from ...catalogo import cargar_catalogo
from ...herramientas import ErrorHerramienta, calcular_precio
from ..base import Agente
from ..medidas import interpretar, normalizar
from ..pdf_simple import DocumentoPDF
from ..schemas import AccionExterna, ResultadoAgente, Tarea, Traspaso, UsoHerramienta
from .diseno import DEFECTOS

EQUIVALENCIAS_MATERIAL = {"melamina": "mdf", "mdp": "mdf", "contrachapado": "pino"}
POR_FONDO = {"mesa", "cama"}  # en estos productos el área es ancho × fondo


class AgentePresupuestos(Agente):
    nombre = "presupuestos"
    implementado = True
    objetivo = ("Convertir un diseño en un presupuesto exacto en PDF, hacer el seguimiento de cada trabajo "
                "y recordar a los clientes los presupuestos pendientes.")
    entradas = ["Traspaso de Diseño (medidas, producto, material, variantes)",
                "Datos del cliente (alias, email) desde el expediente", "Catálogo (data/catalogo.json)"]
    salidas = ["Sección `cliente`, `presupuesto` y `seguimiento`", "presupuesto-<número>.pdf en el expediente",
               "Acción enviar_email (requiere confirmación)", "Traspaso a Producción (requiere aprobación)",
               "Traspaso a Marketing (presupuestos sin respuesta)"]
    herramientas = ["calcular_precio", "generar_pdf", "numerar_presupuesto", "buscar_presupuestos_sin_respuesta",
                    "enviar_email (con confirmación)"]
    limites = ["No envía presupuestos ni recordatorios sin confirmación.",
               "No inventa precios: si el producto no está en el catálogo, pide precio manual.",
               "No pasa a Producción sin la aprobación del usuario (aceptación del cliente y anticipo).",
               "No hace descuentos ni cambia condiciones del catálogo."]
    ejemplos = ["Presupuesta el armario diseñado y prepara el email al cliente",
                "Cotiza una mesa de roble de 2 m por 1 m",
                "¿Qué presupuestos siguen sin respuesta?"]
    recibe_de = ["diseno", "marketing"]
    pasa_a = ["produccion", "marketing", "diseno"]
    palabras_clave = ["presupuesto", "cotiza", "cotizacion", "precio", "cuanto cuesta", "pedido",
                      "recordatorio", "seguimiento"]
    alternativa_manual = "Calcular el precio con el cotizador de la web y enviar el PDF a mano."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        t = normalizar(tarea.peticion)
        if tarea.datos.get("modo") == "seguimiento" or "sin respuesta" in t or "seguimiento" in t:
            return self._seguimiento(tarea)
        return self._presupuesto(tarea, expediente)

    # ------------------------------------------------------------------ presupuesto

    def _presupuesto(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        diseno = (tarea.origen.datos if tarea.origen and tarea.origen.de == "diseno"
                  else expediente.get("diseno") or self._diseno_desde_peticion(tarea.peticion))
        cliente = tarea.datos.get("cliente") or expediente.get("cliente") or {}
        producto = diseno.get("producto_catalogo")
        if not producto:
            return ResultadoAgente(agente=self.nombre, resumen="Este mueble no está en el catálogo.",
                                   incidencias=[f"'{diseno.get('tipo')}' no tiene precio en catálogo: presupuesto manual."])

        supuestos = list(diseno.get("supuestos") or (tarea.origen.pendientes if tarea.origen else []))
        pedido_material = diseno.get("material")
        material = EQUIVALENCIAS_MATERIAL.get(pedido_material, pedido_material) or self.limite("material_por_defecto", "mdf")
        if pedido_material != material:
            supuestos.append(f"Se cotiza en {material.upper() if material == 'mdf' else material} "
                             f"({'material no indicado' if not pedido_material else pedido_material + ' equivalente'})")
        largo = diseno["ancho_m"]
        segundo = diseno["fondo_m"] if producto in POR_FONDO else diseno["alto_m"]
        try:
            calculo = calcular_precio(producto, material, largo, segundo)
        except ErrorHerramienta as error:
            return ResultadoAgente(agente=self.nombre, resumen="No se pudo calcular el precio.",
                                   incidencias=[str(error)],
                                   herramientas=[UsoHerramienta(nombre="calcular_precio", ok=False, resultado=str(error))])

        catalogo = cargar_catalogo()
        negocio = catalogo["negocio"]
        hoy = self.contexto.reloj().date()
        validez = self._dias_validez(negocio["politicas"])
        numero = self._siguiente_numero(hoy.year)
        presupuesto = {
            "numero": numero, "fecha": hoy.isoformat(), "valido_hasta": (hoy + timedelta(days=validez)).isoformat(),
            "concepto": f"{diseno['tipo'].capitalize()} a medida de {material}",
            "medidas_mm": [round(diseno[k] * 1000) for k in ("ancho_m", "alto_m", "fondo_m")],
            "puertas": diseno.get("puertas", 0), "calculo": calculo, "total": calculo["total"],
            "moneda": calculo["moneda"], "anticipo": round(calculo["total"] * 0.5, 2),
            "variantes": diseno.get("variantes", []), "supuestos": supuestos,
        }
        carpeta = self.contexto.carpeta_trabajo(tarea.trabajo_id)
        pdf = self._generar_pdf(carpeta / f"presupuesto-{numero}.pdf", presupuesto, negocio,
                                cliente.get("alias") or cliente.get("id") or "Cliente")
        presupuesto["pdf"] = pdf.name

        herramientas = [
            UsoHerramienta(nombre="calcular_precio",
                           resultado=f"{calculo['madera_necesaria_m2']} m² · {calculo['total']} {calculo['moneda']}"),
            UsoHerramienta(nombre="numerar_presupuesto", resultado=numero),
            UsoHerramienta(nombre="generar_pdf", resultado=pdf.name),
        ]
        acciones, incidencias = [], []
        if cliente.get("email"):
            acciones.append(AccionExterna(
                tipo="enviar_email", agente=self.nombre, destinatario=cliente["email"],
                descripcion=f"Enviar el presupuesto {numero} al cliente {cliente.get('alias', '')}".strip(),
                datos={"numero": numero, "asunto": f"Presupuesto {numero} · {negocio['nombre']}",
                       "adjunto": pdf.name, "total": f"{calculo['total']} {calculo['moneda']}"},
            ))
        else:
            incidencias.append("Falta el email del cliente: el presupuesto queda listo pero sin enviar.")

        recordatorio = hoy + timedelta(days=int(self.limite("dias_recordatorio", 7)))
        resumen = (f"Presupuesto {numero}: {presupuesto['concepto']}, "
                   f"{presupuesto['medidas_mm'][0]} × {presupuesto['medidas_mm'][1]} mm, "
                   f"total {calculo['total']} {calculo['moneda']} (anticipo 50 %: {presupuesto['anticipo']}), "
                   f"entrega en {calculo['dias_entrega']} días. Válido hasta {presupuesto['valido_hasta']}. "
                   f"PDF: {pdf.name}.")
        return ResultadoAgente(
            agente=self.nombre, resumen=resumen, herramientas=herramientas, acciones=acciones, incidencias=incidencias,
            escrituras={
                **({"cliente": {k: v for k, v in cliente.items() if v}} if cliente else {}),
                "presupuesto": presupuesto,
                "seguimiento": {"estado": "pendiente de envío", "recordatorio_el": recordatorio.isoformat()},
            },
            traspasos=[Traspaso(
                trabajo_id=tarea.trabajo_id, de=self.nombre, para="produccion",
                motivo=f"Presupuesto {numero} listo: fabricar cuando el cliente acepte",
                datos={"numero": numero, "producto": calculo["producto"], "material": material,
                       "medidas_mm": presupuesto["medidas_mm"], "puertas": presupuesto["puertas"],
                       "total": calculo["total"]},
                pendientes=["Aceptación del cliente", "Anticipo del 50 %"], requiere_aprobacion=True,
            )],
        )

    def tras_accion(self, accion, ejecutada: bool, expediente: dict) -> dict:
        if accion.tipo != "enviar_email" or "numero" not in accion.datos or "recordatorio" in accion.datos:
            return {}
        if ejecutada:
            return {"seguimiento": {"estado": "enviado", "enviado_el": self.contexto.reloj().date().isoformat()}}
        return {"seguimiento": {"estado": "pendiente de envío (no confirmado)"}}

    # ------------------------------------------------------------------ seguimiento

    def _seguimiento(self, tarea: Tarea) -> ResultadoAgente:
        hoy = self.contexto.reloj().date()
        dias_recordar = int(self.limite("dias_recordatorio", 7))
        dias_marketing = int(self.limite("dias_pasar_a_marketing", 14))
        recordar, a_marketing = [], []
        for ruta in sorted(self.contexto.config.expedientes_dir.glob("*/expediente.json")):
            secciones = json.loads(ruta.read_text(encoding="utf-8"))["secciones"]
            seg, pres = secciones.get("seguimiento", {}), secciones.get("presupuesto", {})
            if seg.get("estado") != "enviado" or seg.get("respuesta"):
                continue
            dias = (hoy - date.fromisoformat(seg["enviado_el"])).days
            caso = {"trabajo_id": ruta.parent.name, "numero": pres.get("numero"), "dias": dias,
                    "cliente": secciones.get("cliente", {}).get("alias", "?"),
                    "email": secciones.get("cliente", {}).get("email")}
            if dias >= dias_marketing:
                a_marketing.append(caso)
            elif dias >= dias_recordar:
                recordar.append(caso)

        acciones = [AccionExterna(
            tipo="enviar_email", agente=self.nombre, destinatario=c["email"],
            descripcion=f"Recordatorio del presupuesto {c['numero']} ({c['dias']} días sin respuesta)",
            datos={"numero": c["numero"], "recordatorio": True, "asunto": f"¿Pudiste revisar el presupuesto {c['numero']}?"},
        ) for c in recordar if c["email"]]
        traspasos = []
        if a_marketing:
            traspasos.append(Traspaso(
                trabajo_id=tarea.trabajo_id, de=self.nombre, para="marketing",
                motivo=f"{len(a_marketing)} presupuestos llevan {dias_marketing}+ días sin respuesta",
                datos={"presupuestos": [{k: v for k, v in c.items() if k != "email"} for c in a_marketing]},
                pendientes=["Decidir mensaje de seguimiento comercial"],
            ))
        resumen = (f"Revisados los presupuestos enviados: {len(recordar)} para recordatorio "
                   f"y {len(a_marketing)} para seguimiento de Marketing.")
        return ResultadoAgente(
            agente=self.nombre, resumen=resumen, acciones=acciones, traspasos=traspasos,
            herramientas=[UsoHerramienta(nombre="buscar_presupuestos_sin_respuesta",
                                         resultado=f"{len(recordar) + len(a_marketing)} pendientes")],
        )

    # ------------------------------------------------------------------ utilidades

    @staticmethod
    def _diseno_desde_peticion(peticion: str) -> dict:
        pedido = interpretar(peticion)
        tipo = pedido["tipo"]
        if tipo is None:
            return {"tipo": None, "producto_catalogo": None}
        d = DEFECTOS[tipo]
        return {"tipo": tipo, "producto_catalogo": d["producto"], "material": pedido["material"],
                "ancho_m": pedido["ancho_m"] or 1.0, "alto_m": pedido["alto_m"] or d["alto_m"],
                "fondo_m": pedido["fondo_m"] or d["fondo_m"], "puertas": pedido["puertas"] or 0,
                "supuestos": ["Medidas no indicadas completadas con estándar (sin pasar por Diseño)"]}

    @staticmethod
    def _dias_validez(politicas: list[str]) -> int:
        for p in politicas:
            m = re.search(r"v[aá]lidas? por (\d+) d[ií]as", p)
            if m:
                return int(m.group(1))
        return 15

    def _siguiente_numero(self, anio: int) -> str:
        ruta = self.contexto.config.datos_dir / "contadores.json"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        contadores = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
        clave = f"presupuestos_{anio}"
        contadores[clave] = contadores.get(clave, 0) + 1
        ruta.write_text(json.dumps(contadores, indent=2), encoding="utf-8")
        return f"P-{anio}-{contadores[clave]:04d}"

    @staticmethod
    def _generar_pdf(ruta, p: dict, negocio: dict, cliente: str):
        doc = DocumentoPDF()
        x, y = 56, 70
        doc.texto(x, y, negocio["nombre"], 20, negrita=True)
        doc.texto(x, y + 18, negocio["direccion"] + " · " + negocio["telefono"], 9, gris=0.35)
        doc.texto(400, y, f"Presupuesto {p['numero']}", 12, negrita=True)
        doc.texto(400, y + 16, f"Fecha: {p['fecha']}", 9)
        doc.texto(400, y + 29, f"Válido hasta: {p['valido_hasta']}", 9)
        y += 60
        doc.linea(x, y, 540, y, 1)
        doc.texto(x, y + 22, f"Cliente: {cliente}", 11)
        y += 60
        doc.texto(x, y, p["concepto"], 14, negrita=True)
        ancho, alto, fondo = p["medidas_mm"]
        doc.texto(x, y + 18, f"Medidas: {ancho} × {alto} × {fondo} mm (ancho × alto × fondo)"
                  + (f" · {p['puertas']} puertas" if p["puertas"] else ""), 10)
        c = p["calculo"]
        y += 50
        filas = [("Madera necesaria", f"{c['madera_necesaria_m2']} m²"),
                 ("Costo del material", f"{c['costo_material']} {c['moneda']}"),
                 ("Mano de obra", f"{c['mano_de_obra']} {c['moneda']}"),
                 ("Plazo de entrega", f"{c['dias_entrega']} días")]
        for etiqueta, valor in filas:
            doc.texto(x, y, etiqueta, 10, gris=0.3)
            doc.texto(400, y, valor, 10)
            doc.linea(x, y + 7, 540, y + 7, 0.3, gris=0.7)
            y += 22
        y += 8
        doc.texto(x, y, "TOTAL", 12, negrita=True)
        doc.texto(400, y, f"{p['total']} {p['moneda']}", 14, negrita=True)
        doc.texto(x, y + 18, f"Anticipo para iniciar (50 %): {p['anticipo']} {p['moneda']}", 10)
        y += 50
        if p["variantes"]:
            doc.texto(x, y, "Variantes disponibles (precio a confirmar)", 11, negrita=True)
            for v in p["variantes"]:
                y += 16
                doc.texto(x + 10, y, "· " + (v if isinstance(v, str) else v.get("nombre", "")), 10)
            y += 30
        if p["supuestos"]:
            doc.texto(x, y, "Supuestos", 11, negrita=True)
            for s in p["supuestos"]:
                for linea in textwrap.wrap("· " + s, 95):
                    y += 15
                    doc.texto(x + 10, y, linea, 9)
            y += 30
        doc.texto(x, y, "Condiciones", 11, negrita=True)
        for politica in negocio["politicas"]:
            for linea in textwrap.wrap("· " + politica, 95):
                y += 15
                doc.texto(x + 10, y, linea, 9)
        doc.texto(x, 800, "Precio calculado con el catálogo del taller. Documento generado por el asistente.", 8, gris=0.5)
        return doc.guardar(ruta)
