"""Orquestador: recibe la petición, decide el agente o la secuencia, enseña el plan,
sigue el trabajo hasta el final (traspasos, confirmaciones, límites) y devuelve
un único resultado. Todo queda en el expediente y en el log .md.
"""

from collections import Counter, deque
from typing import Callable

from .acciones import ejecutar_accion
from .base import Contexto
from .confirmacion import Confirmador, denegar_todo
from .configuracion import Configuracion, cargar_configuracion
from .equipo import REGISTRO
from .expediente import ConflictoPropiedad, Expediente
from .medidas import interpretar, normalizar
from .registro import Registro
from .schemas import (NOMBRES, AccionExterna, PasoPlan, Plan, ResultadoAgente, ResultadoFinal,
                      SolicitudConfirmacion, Tarea, ahora)

# Secuencias de agentes predefinidas (flujos de punta a punta).
FLUJOS = {
    "medidas_a_factura": ["diseno", "presupuestos", "produccion", "inventario", "administrativo"],
    "cotizacion_con_diseno": ["diseno", "presupuestos"],
    "seguimiento_presupuestos": ["presupuestos", "marketing"],
    "reposicion_stock": ["inventario"],
}

OBJETIVOS = {
    "diseno": "Interpretar medidas, proponer variantes, plano y ficha con enlace al modelo 3D",
    "presupuestos": "Calcular el precio con el catálogo, generar el PDF y preparar el envío",
    "produccion": "Despiece, optimización de corte y lista de materiales",
    "inventario": "Comprobar stock, reservar material y proponer pedidos a proveedor",
    "administrativo": "Preparar la factura de anticipo y el registro contable",
    "marketing": "Seguimiento comercial de presupuestos sin respuesta",
    "publicidad": "Campañas de anuncios y control de gasto",
}

_A_FACTURA = ("hasta la factura", "punta a punta", "de principio a fin", "fabricar y facturar")
_SEGUIMIENTO = ("sin respuesta", "seguimiento de presupuestos", "presupuestos pendientes", "no han respondido")
_REPOSICION = ("stock bajo", "reponer", "reposicion", "falta material", "pedido a proveedor")


class Orquestador:
    def __init__(self, config: Configuracion | None = None, confirmador: Confirmador = denegar_todo,
                 reloj=ahora, al_mostrar_plan: Callable[[Plan], None] | None = None):
        self.config = config or cargar_configuracion()
        self.contexto = Contexto(self.config, reloj)
        self.confirmador = confirmador
        self.al_mostrar_plan = al_mostrar_plan
        self.agentes = {nombre: clase(self.contexto) for nombre, clase in REGISTRO.items()}

    # ------------------------------------------------------------------ enrutado

    def enrutar(self, peticion: str) -> tuple[str, list[str]]:
        """Devuelve (flujo, agentes en orden). Reglas deterministas; sin coincidencias -> ([], 'sin_agente')."""
        t = normalizar(peticion)
        pedido = interpretar(peticion)
        tiene_mueble = pedido["tipo"] is not None and any(pedido[k] for k in ("ancho_m", "alto_m", "fondo_m"))
        if tiene_mueble and any(p in t for p in _A_FACTURA):
            return "medidas_a_factura", FLUJOS["medidas_a_factura"]
        if any(p in t for p in _SEGUIMIENTO):
            return "seguimiento_presupuestos", FLUJOS["seguimiento_presupuestos"]
        if any(p in t for p in _REPOSICION):
            return "reposicion_stock", FLUJOS["reposicion_stock"]
        if tiene_mueble:
            return "cotizacion_con_diseno", FLUJOS["cotizacion_con_diseno"]

        puntos = Counter()
        for nombre, agente in self.agentes.items():
            puntos[nombre] = sum(1 for palabra in agente.palabras_clave if palabra in t)
        mejor, n = puntos.most_common(1)[0]
        if n == 0:
            # TODO: con LLM_API_KEY, pedir al modelo que elija agente usando prompts/orquestador.md.
            return "sin_agente", []
        return "directo", [mejor]

    def planificar(self, trabajo_id: str, peticion: str) -> Plan:
        flujo, ruta = self.enrutar(peticion)
        pasos = [PasoPlan(n=i, agente=a, objetivo=OBJETIVOS[a]) for i, a in enumerate(ruta, start=1)]
        return Plan(trabajo_id=trabajo_id, flujo=flujo, pasos=pasos)

    # ------------------------------------------------------------------ ejecución

    def atender(self, peticion: str, cliente: dict | None = None, trabajo_id: str | None = None,
                datos: dict | None = None) -> ResultadoFinal:
        trabajo_id = trabajo_id or f"T-{self.contexto.reloj():%Y%m%d-%H%M%S}"
        cliente = cliente or {}
        expediente = Expediente.abrir(trabajo_id, self.config.expedientes_dir)
        registro = Registro(trabajo_id, cliente.get("id") or cliente.get("alias") or "sin cliente",
                            self.config.logs_dir, self.config.log_activo, self.config.log_nivel, self.contexto.reloj)
        registro.turno("usuario", "orquestador", peticion)

        plan = self.planificar(trabajo_id, peticion)
        ruta = [p.agente for p in plan.pasos]
        pendientes: list[str] = []
        resumenes: list[str] = []

        if not ruta:
            texto = ("No sé qué agente debe atender esta petición. Indica el mueble y sus medidas, "
                     "o di si es un presupuesto, producción, stock, facturas o marketing.")
            registro.cerrar("sin agente", texto)
            return ResultadoFinal(trabajo_id=trabajo_id, estado="sin agente", resumen=texto, plan=plan,
                                  log=str(registro.archivo) if registro.activo else None)

        registro.decision(f"Flujo elegido: {plan.flujo} ({' -> '.join(NOMBRES[a] for a in ruta)}).")
        if len(ruta) > 1:
            registro.plan(plan)
            if self.al_mostrar_plan:
                self.al_mostrar_plan(plan)
        self._escribir(expediente, registro, "orquestador", "estado",
                       {"peticion": peticion, "flujo": plan.flujo, "estado": "en curso"})

        cola = deque([(ruta[0], Tarea(trabajo_id=trabajo_id, peticion=peticion,
                                      datos={**(datos or {}), "cliente": cliente}))])
        pasos = 0
        pares: Counter = Counter()
        max_pasos = self.config.tope("max_pasos", 12)
        max_par = self.config.tope("max_traspasos_mismo_par", 2)
        detenido = None

        while cola:
            nombre, tarea = cola.popleft()
            paso = next((p for p in plan.pasos if p.agente == nombre and p.estado == "pendiente"), None)
            if pasos >= max_pasos:
                detenido = f"límite de {max_pasos} pasos alcanzado"
                registro.decision(f"Me detengo: {detenido}. Revisa el trabajo antes de seguir.")
                break
            pasos += 1

            if not self.config.activo(nombre):
                agente = self.agentes.get(nombre)
                manual = agente.alternativa_manual if agente else "Hacerlo a mano."
                registro.decision(f"{NOMBRES[nombre]} está desactivado y no recibe trabajo. Alternativa manual: {manual}")
                pendientes.append(f"{NOMBRES[nombre]} (desactivado): {manual}")
                if paso:
                    paso.estado = "omitido"
                continue

            origen = f" (viene de {NOMBRES[tarea.origen.de]}: {tarea.origen.motivo})" if tarea.origen else ""
            registro.turno("orquestador", nombre, f"Tarea: {tarea.peticion}{origen}")
            resultado = self._ejecutar_con_reintentos(nombre, tarea, expediente, registro)
            if resultado is None:
                if paso:
                    paso.estado = "bloqueado"
                detenido = f"{NOMBRES[nombre]} falló tras varios intentos"
                break

            for seccion, contenido in resultado.escrituras.items():
                self._escribir(expediente, registro, nombre, seccion, contenido)
            nota = "\n\n_Resultado simulado (agente esqueleto, ver TODO)._" if resultado.simulado else ""
            incidencias = "".join(f"\n\n**Incidencia:** {i}" for i in resultado.incidencias)
            registro.turno(nombre, "orquestador", resultado.resumen + incidencias + nota, resultado.herramientas)
            resumenes.append(f"- **{NOMBRES[nombre]}**: {resultado.resumen}")
            pendientes += [f"{NOMBRES[nombre]}: {i}" for i in resultado.incidencias]
            if paso:
                paso.estado = "hecho"

            for accion in resultado.acciones:
                if not self._confirmar_y_ejecutar(accion, trabajo_id, expediente, registro):
                    pendientes.append(f"Sin confirmar: {accion.descripcion}")

            for t in resultado.traspasos:
                registro.traspaso(t)
                if t.para not in ruta:
                    pendientes.append(f"{NOMBRES[t.para]}: {t.motivo} (siguiente fase, fuera de este plan)")
                    continue
                pares[(t.de, t.para)] += 1
                if pares[(t.de, t.para)] > max_par:
                    registro.decision(f"Posible bucle {NOMBRES[t.de]} -> {NOMBRES[t.para]}: no reenvío el trabajo.")
                    pendientes.append(f"Revisar bucle entre {NOMBRES[t.de]} y {NOMBRES[t.para]}")
                    continue
                if t.requiere_aprobacion:
                    aprobacion = AccionExterna(
                        tipo="aprobar_traspaso", agente=t.de, destinatario=NOMBRES[t.para],
                        descripcion=f"Pasar el trabajo de {NOMBRES[t.de]} a {NOMBRES[t.para]}: {t.motivo}",
                        datos={"pendientes": t.pendientes})
                    if not self._confirmar(aprobacion, trabajo_id, registro):
                        siguiente = next((p for p in plan.pasos if p.agente == t.para and p.estado == "pendiente"), None)
                        if siguiente:
                            siguiente.estado = "en espera"
                        pendientes.append(f"En espera de tu aprobación: {t.motivo}")
                        continue
                cola.append((t.para, Tarea(trabajo_id=trabajo_id, peticion=tarea.peticion,
                                           datos={**t.datos, "cliente": cliente}, origen=t)))

        estado = self._estado_final(plan, detenido)
        self._escribir(expediente, registro, "orquestador", "estado",
                       {"estado": estado, "plan": [p.model_dump() for p in plan.pasos], "pendientes": pendientes})
        expediente.guardar()

        resumen = "\n".join(resumenes)
        if pendientes:
            resumen += "\n\n**Pendiente:**\n" + "\n".join(f"- {p}" for p in pendientes)
        resumen += f"\n\nExpediente: `{expediente.ruta_md.name}` del trabajo {trabajo_id}."
        registro.cerrar(estado, resumen)
        return ResultadoFinal(trabajo_id=trabajo_id, estado=estado, resumen=resumen, plan=plan,
                              pendientes=pendientes, log=str(registro.archivo) if registro.activo else None,
                              expediente=str(expediente.ruta_md))

    # ------------------------------------------------------------------ auxiliares

    def _ejecutar_con_reintentos(self, nombre, tarea, expediente, registro) -> ResultadoAgente | None:
        intentos = self.config.tope("max_reintentos", 2) + 1
        for intento in range(1, intentos + 1):
            try:
                return self.agentes[nombre].ejecutar(tarea, expediente.leer())
            except Exception as error:  # el orquestador nunca se cae por un agente
                registro.decision(f"{NOMBRES[nombre]} falló (intento {intento}/{intentos}): {error}")
        return None

    def _escribir(self, expediente, registro, agente, seccion, contenido) -> None:
        try:
            expediente.escribir(agente, seccion, contenido)
            expediente.guardar()
        except ConflictoPropiedad as error:
            registro.decision(f"Escritura rechazada: {error} Se notifica al orquestador y no se modifica.")

    def _confirmar(self, accion: AccionExterna, trabajo_id: str, registro: Registro) -> bool:
        solicitud = SolicitudConfirmacion(trabajo_id=trabajo_id, accion=accion)
        registro.confirmacion_pedida(solicitud)
        aprobada = bool(self.confirmador(solicitud))
        registro.confirmacion_recibida(solicitud, aprobada)
        return aprobada

    def _confirmar_y_ejecutar(self, accion, trabajo_id, expediente, registro) -> bool:
        aprobada = self._confirmar(accion, trabajo_id, registro)
        agente = self.agentes[accion.agente]
        if aprobada:
            uso = ejecutar_accion(accion, trabajo_id, self.contexto)
            registro.turno("orquestador", accion.agente, f"Acción ejecutada: {accion.descripcion}", [uso])
        for seccion, contenido in agente.tras_accion(accion, aprobada, expediente.leer()).items():
            self._escribir(expediente, registro, accion.agente, seccion, contenido)
        return aprobada

    @staticmethod
    def _estado_final(plan: Plan, detenido: str | None) -> str:
        if detenido:
            return f"detenido ({detenido})"
        estados = {p.estado for p in plan.pasos}
        if "en espera" in estados:
            return "en espera de aprobación"
        if estados <= {"hecho"}:
            return "completado"
        if "hecho" in estados:
            return "completado con pasos omitidos"
        return "sin completar"
