"""Agentes en esqueleto: interfaz, ficha, prompt y traspasos definidos; la lógica real es TODO.

Devuelven resultados SIMULADOS (marcados con simulado=True) para que los flujos
de punta a punta se puedan probar. Cada TODO indica qué falta para hacerlos reales.
"""

import math

from ...catalogo import cargar_catalogo
from ..base import Agente
from ..schemas import AccionExterna, ResultadoAgente, Tarea, Traspaso, UsoHerramienta


class AgenteProduccion(Agente):
    nombre = "produccion"
    objetivo = "Preparar la fabricación: despiece, optimización de corte, archivos CNC y lista de materiales."
    entradas = ["Traspaso de Presupuestos aprobado", "Sección `diseno` (componentes y medidas)"]
    salidas = ["Secciones `despiece` y `materiales`", "Archivos de corte / CNC", "Traspaso a Inventario"]
    herramientas = ["TODO: despiece_desde_diseno", "TODO: optimizar_corte (guillotina sobre tablero 2440×1830)",
                    "TODO: exportar_cnc (DXF)", "lista_materiales"]
    limites = ["No inicia la fabricación sin presupuesto aceptado y anticipo cobrado.",
               "No cambia medidas del diseño: si ve un problema lo notifica al orquestador."]
    ejemplos = ["Despiece del armario P-2026-0001", "Optimiza el corte de los tableros de esta semana",
                "Genera el DXF de las puertas"]
    recibe_de = ["presupuestos", "diseno"]
    pasa_a = ["inventario", "diseno"]
    palabras_clave = ["despiece", "corte", "cnc", "lista de materiales", "fabricar", "produccion", "dxf"]
    alternativa_manual = "Hacer el despiece en la hoja de corte habitual."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        # TODO: despiece real por pieza (cantos, vetas, holguras) y optimización de corte.
        componentes = expediente.get("diseno", {}).get("componentes", [])
        area = sum(c["cantidad"] * c["medidas_mm"][0] * c["medidas_mm"][1] for c in componentes) / 1e6
        largo, ancho = self.limite("tablero_m", [2.44, 1.83])
        tableros = max(1, math.ceil(area * 1.15 / (largo * ancho)))  # 15 % de merma estimada
        puertas = tarea.datos.get("puertas", 0)
        herrajes = {"bisagras": puertas * 2, "tiradores": puertas}
        material = tarea.datos.get("material", "mdf")
        return ResultadoAgente(
            agente=self.nombre, simulado=True,
            resumen=f"Despiece estimado: {len(componentes)} tipos de pieza, {area:.2f} m² → {tableros} tableros "
                    f"de {material}; herrajes: {herrajes['bisagras']} bisagras, {herrajes['tiradores']} tiradores.",
            herramientas=[UsoHerramienta(nombre="lista_materiales", resultado=f"{tableros} tableros (estimado)")],
            escrituras={"despiece": {"piezas": componentes, "area_m2": round(area, 2), "estado": "SIMULADO"},
                        "materiales": {"material": material, "tableros": tableros, "area_m2": round(area, 2),
                                       "herrajes": herrajes}},
            traspasos=[Traspaso(trabajo_id=tarea.trabajo_id, de=self.nombre, para="inventario",
                                motivo="Reservar material para fabricar",
                                datos={"material": material, "area_m2": round(area, 2), "tableros": tableros,
                                       "herrajes": herrajes})],
        )


class AgenteInventario(Agente):
    nombre = "inventario"
    objetivo = "Controlar el stock de tableros y herrajes, avisar de reposiciones y preparar pedidos a proveedores."
    entradas = ["Traspaso de Producción (material necesario)", "Stock (hoy: data/catalogo.json)",
                "Petición de revisión de stock"]
    salidas = ["Secciones `inventario` y `compras`", "Acción hacer_pedido (requiere confirmación)",
               "Traspaso a Administrativo (coste de material)"]
    herramientas = ["consultar_stock", "TODO: reservar_material", "proponer_pedido",
                    "hacer_pedido (con confirmación)", "TODO: precios reales de proveedor"]
    limites = ["No hace pedidos sin confirmación.",
               "Pedidos por encima de pedido_max_usd se marcan para revisión aunque se confirmen.",
               "No modifica el despiece ni los precios de venta."]
    ejemplos = ["Reserva el material del armario", "¿Qué tableros tienen stock bajo?",
                "Prepara el pedido de reposición de nogal"]
    recibe_de = ["produccion"]
    pasa_a = ["administrativo", "produccion"]
    palabras_clave = ["stock", "inventario", "reponer", "reposicion", "proveedor", "herrajes", "tableros"]
    alternativa_manual = "Revisar el almacén y llamar al proveedor."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        materiales = cargar_catalogo()["materiales"]
        minimo = self.limite("stock_minimo_m2", 15)
        if tarea.origen and tarea.origen.de == "produccion":
            return self._reservar(tarea, materiales, minimo)
        # Flujo c: revisión de stock -> propuesta de pedido (rol de compras).
        bajos = {n: m for n, m in materiales.items() if m["stock_m2"] < minimo}
        lineas = [{"material": n, "stock_m2": m["stock_m2"], "pedir_m2": 2 * minimo - m["stock_m2"],
                   "coste_estimado": (2 * minimo - m["stock_m2"]) * m["precio_m2"]} for n, m in bajos.items()]
        total = sum(l["coste_estimado"] for l in lineas)
        incidencias = []
        if total > self.limite("pedido_max_usd", 1500):
            incidencias.append(f"Pedido de {total} USD por encima del máximo: revisar antes de confirmar.")
        acciones = [AccionExterna(
            tipo="hacer_pedido", agente=self.nombre, destinatario="Proveedor principal (PROVEEDOR_EMAIL en .env)",
            descripcion=f"Pedido de reposición: {', '.join(l['material'] for l in lineas)}",
            datos={"lineas": lineas, "total_estimado_usd": total},
        )] if lineas else []
        return ResultadoAgente(
            agente=self.nombre, simulado=True, acciones=acciones, incidencias=incidencias,
            resumen=(f"Stock bajo en {len(lineas)} materiales ({', '.join(bajos)}); propuesta de pedido "
                     f"de ~{total} USD (coste estimado con precio de catálogo, TODO precio de proveedor).")
                    if lineas else "Todo el stock está por encima del mínimo.",
            herramientas=[UsoHerramienta(nombre="consultar_stock", resultado=f"{len(materiales)} materiales revisados"),
                          UsoHerramienta(nombre="proponer_pedido", resultado=f"{len(lineas)} líneas")],
            escrituras={"compras": {"propuesta": lineas, "total_estimado_usd": total, "estado": "propuesto"}},
        )

    def _reservar(self, tarea, materiales, minimo) -> ResultadoAgente:
        # TODO: inventario real (tableros enteros, retales y herrajes) en la BD del panel /admin.
        material = tarea.datos.get("material", "mdf")
        info = materiales.get(material, {"stock_m2": 0, "precio_m2": 0})
        necesario = tarea.datos.get("area_m2", 0) * 1.15
        queda = info["stock_m2"] - necesario
        acciones = []
        if queda < minimo:
            acciones.append(AccionExterna(
                tipo="hacer_pedido", agente=self.nombre, destinatario="Proveedor principal",
                descripcion=f"Reponer {material}: quedarían {queda:.1f} m² tras este trabajo",
                datos={"material": material, "pedir_m2": round(2 * minimo - queda, 1)}))
        coste = round(necesario * info["precio_m2"], 2)
        return ResultadoAgente(
            agente=self.nombre, simulado=True, acciones=acciones,
            resumen=f"Reservados {necesario:.2f} m² de {material} (quedan {queda:.1f} m²). Coste de material ~{coste} USD.",
            herramientas=[UsoHerramienta(nombre="consultar_stock", resultado=f"{material}: {info['stock_m2']} m²")],
            escrituras={"inventario": {"reservado_m2": round(necesario, 2), "material": material, "estado": "SIMULADO"}},
            traspasos=[Traspaso(trabajo_id=tarea.trabajo_id, de=self.nombre, para="administrativo",
                                motivo="Material reservado: preparar factura de anticipo",
                                datos={"coste_material": coste, "material": material})],
        )


class AgenteAdministrativo(Agente):
    nombre = "administrativo"
    objetivo = "Facturas, cobros pendientes, gastos, resúmenes para la gestoría y calendario de impuestos."
    entradas = ["Sección `presupuesto` (total, anticipo)", "Traspaso de Inventario (coste de material)",
                "Gastos y cobros (TODO: BD del panel /admin)"]
    salidas = ["Sección `facturas`", "Acción emitir_factura (requiere confirmación)",
               "TODO: resumen mensual para la gestoría", "TODO: avisos de plazos de impuestos"]
    herramientas = ["preparar_factura", "emitir_factura (con confirmación)", "TODO: cobros_pendientes",
                    "TODO: resumen_gestoria", "TODO: calendario_impuestos"]
    limites = ["No emite facturas ni registra cobros sin confirmación.",
               "No presenta impuestos ni contacta con la gestoría por su cuenta.",
               "Los datos fiscales de clientes viven fuera del repo (AGENTES_DATOS_DIR)."]
    ejemplos = ["Factura de anticipo del presupuesto P-2026-0001", "¿Qué cobros están pendientes?",
                "Resumen de gastos de noviembre para la gestoría"]
    recibe_de = ["inventario", "presupuestos"]
    pasa_a = []
    palabras_clave = ["factura", "cobro", "gasto", "gestoria", "impuesto", "iva", "contabilidad"]
    alternativa_manual = "Emitir la factura desde el programa de facturación habitual."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        # TODO: numeración fiscal correlativa, impuestos según país y conexión con el programa de facturación.
        pres = expediente.get("presupuesto", {})
        anticipo = pres.get("anticipo", 0)
        acciones = [AccionExterna(
            tipo="emitir_factura", agente=self.nombre, destinatario=expediente.get("cliente", {}).get("alias", "cliente"),
            descripcion=f"Emitir factura de anticipo (50 %) del presupuesto {pres.get('numero')}",
            datos={"presupuesto": pres.get("numero"), "importe": anticipo, "moneda": pres.get("moneda", "USD")},
        )] if pres else []
        return ResultadoAgente(
            agente=self.nombre, simulado=True, acciones=acciones,
            resumen=f"Factura de anticipo preparada: {anticipo} {pres.get('moneda', 'USD')} "
                    f"(margen bruto estimado sobre material: {pres.get('total', 0) - tarea.datos.get('coste_material', 0)}).",
            herramientas=[UsoHerramienta(nombre="preparar_factura", resultado=f"borrador anticipo {anticipo}")],
            escrituras={"facturas": {"anticipo": {"importe": anticipo, "estado": "borrador"}}},
        )


class AgenteMarketing(Agente):
    nombre = "marketing"
    objetivo = ("Redes sociales, SEO local, reseñas, seguimiento comercial de presupuestos, "
                "emails a clientes antiguos e informe mensual.")
    entradas = ["Traspaso de Presupuestos (presupuestos sin respuesta)", "Fichas de producto de Diseño",
                "TODO: métricas de web y redes"]
    salidas = ["Sección `marketing`", "Acciones enviar_email / publicar (requieren confirmación)",
               "TODO: informe mensual .md"]
    herramientas = ["redactar_seguimiento", "enviar_email (con confirmación)", "TODO: publicar_redes",
                    "TODO: auditoria_seo_local", "TODO: pedir_resenas", "TODO: informe_mensual"]
    limites = ["No publica ni envía emails sin confirmación.", "Respeta emails_por_dia y las bajas de clientes.",
               "No promete descuentos ni condiciones distintas al catálogo."]
    ejemplos = ["Seguimiento de los presupuestos sin respuesta", "Post del armario terminado para Instagram",
                "Informe de marketing de octubre"]
    recibe_de = ["presupuestos", "diseno"]
    pasa_a = ["presupuestos", "publicidad"]
    palabras_clave = ["redes", "instagram", "seo", "resenas", "newsletter", "informe mensual", "clientes antiguos"]
    alternativa_manual = "Llamar o escribir a mano a los clientes."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        # TODO: textos con LLM (prompts/marketing.md), segmentación y límite emails_por_dia real.
        casos = tarea.datos.get("presupuestos", [])
        acciones = [AccionExterna(
            tipo="enviar_email", agente=self.nombre, destinatario=", ".join(c["cliente"] for c in casos),
            descripcion=f"Email de seguimiento comercial a {len(casos)} clientes con presupuesto sin respuesta",
            datos={"presupuestos": [c["numero"] for c in casos], "plantilla": "seguimiento_amable"},
        )] if casos else []
        return ResultadoAgente(
            agente=self.nombre, simulado=True, acciones=acciones,
            resumen=f"Campaña de seguimiento preparada para {len(casos)} presupuestos." if casos
                    else "No hay presupuestos para seguimiento.",
            herramientas=[UsoHerramienta(nombre="redactar_seguimiento", resultado=f"{len(casos)} destinatarios")],
            escrituras={"marketing": {"seguimiento": casos, "estado": "SIMULADO"}},
        )


class AgentePublicidad(Agente):
    nombre = "publicidad"
    objetivo = "Campañas en Google Ads y Meta, anuncios con textos y creatividades, y gasto por presupuesto conseguido."
    entradas = ["Fichas y renders de Diseño", "Presupuesto mensual (limites.gasto_max_mes_usd)",
                "Presupuestos conseguidos (para coste por presupuesto)"]
    salidas = ["Sección `publicidad`", "Acción gastar_anuncios (requiere confirmación)"]
    herramientas = ["TODO: crear_campana_google_ads", "TODO: crear_campana_meta", "TODO: informe_coste_por_presupuesto"]
    limites = ["Desactivado por defecto.", "Nunca gasta sin confirmación ni por encima de gasto_max_mes_usd."]
    ejemplos = ["Campaña local para armarios a medida", "¿Cuánto nos cuesta cada presupuesto conseguido?"]
    recibe_de = ["marketing"]
    pasa_a = ["marketing"]
    palabras_clave = ["anuncio", "google ads", "meta ads", "campana pagada", "publicidad"]
    alternativa_manual = "Gestionar las campañas a mano desde Google Ads o Meta Business."

    def ejecutar(self, tarea: Tarea, expediente: dict) -> ResultadoAgente:
        # TODO: integración con las APIs de anuncios y control de gasto.
        return ResultadoAgente(agente=self.nombre, simulado=True,
                               resumen="Esqueleto: sin integración con plataformas de anuncios.")
