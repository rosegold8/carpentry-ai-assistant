"""Pruebas del equipo de agentes: enrutado, traspasos, confirmación humana, log .md y privacidad."""

import json
from datetime import date, datetime, timedelta

import pytest

from carpinteria.agentes.confirmacion import ConfirmadorGuion
from carpinteria.agentes.configuracion import cargar_configuracion
from carpinteria.agentes.expediente import ConflictoPropiedad, Expediente
from carpinteria.agentes.medidas import interpretar
from carpinteria.agentes.orquestador import Orquestador
from carpinteria.agentes.privacidad import enmascarar

HORA = datetime(2026, 11, 16, 14, 32)
CLIENTE = {"id": "C-014", "alias": "C-014", "email": "ana.perez@example.com", "telefono": "+58 412 555 0199"}
PETICION = "armario de 2,4 m con 3 puertas"


@pytest.fixture
def config(tmp_path):
    return cargar_configuracion(logs_dir=tmp_path / "logs", datos_dir=tmp_path / "datos")


def orquestador(config, respuestas=False, **kw):
    confirmador = ConfirmadorGuion(respuestas)
    return Orquestador(config, confirmador=confirmador, reloj=lambda: HORA, **kw), confirmador


# --- Enrutado ---

@pytest.mark.parametrize("peticion, flujo, agentes", [
    (PETICION, "cotizacion_con_diseno", ["diseno", "presupuestos"]),
    ("Armario de 2,4 m con 3 puertas, hasta la factura", "medidas_a_factura",
     ["diseno", "presupuestos", "produccion", "inventario", "administrativo"]),
    ("¿Qué presupuestos siguen sin respuesta?", "seguimiento_presupuestos", ["presupuestos", "marketing"]),
    ("Hay stock bajo de nogal, hay que reponer", "reposicion_stock", ["inventario"]),
    ("Haz el despiece y el archivo CNC", "directo", ["produccion"]),
    ("¿Qué cobros y facturas tenemos pendientes?", "directo", ["administrativo"]),
    ("Ideas para Instagram y reseñas", "directo", ["marketing"]),
    ("hola", "sin_agente", []),
])
def test_enrutado(config, peticion, flujo, agentes):
    orq, _ = orquestador(config)
    assert orq.enrutar(peticion) == (flujo, agentes)


def test_interpretar_medidas():
    p = interpretar("Armario de 2,4 m con 3 puertas")
    assert (p["tipo"], p["ancho_m"], p["puertas"]) == ("armario", 2.4, 3)
    p = interpretar("Librero de cedro de 1.8 m de alto por 0.9 m de ancho")
    assert (p["tipo"], p["alto_m"], p["ancho_m"], p["material"]) == ("librero", 1.8, 0.9, "cedro")
    p = interpretar("closet 240 x 200 x 60 cm, correderas")
    assert (p["ancho_m"], p["alto_m"], p["fondo_m"], p["correderas"]) == (2.4, 2.0, 0.6, True)


# --- Traspaso Diseño -> Presupuestos ---

def test_traspaso_diseno_a_presupuestos(config):
    orq, _ = orquestador(config)
    r = orq.atender(PETICION, cliente=CLIENTE, trabajo_id="T-1")

    assert [p.estado for p in r.plan.pasos] == ["hecho", "hecho"]
    exp = Expediente.abrir("T-1", config.expedientes_dir).leer()
    assert exp["diseno"]["puertas"] == 3 and exp["diseno"]["ancho_m"] == 2.4
    assert exp["modelos_3d"]["plano_svg"] == "plano-frontal.svg"
    # Presupuestos usó los datos de Diseño y el catálogo real (closet de MDF 2,4 × 2,0 m).
    assert exp["presupuesto"]["numero"] == "P-2026-0001"
    assert exp["presupuesto"]["total"] == 734.0
    assert exp["presupuesto"]["medidas_mm"] == [2400, 2000, 600]
    pdf = config.expedientes_dir / "T-1" / "presupuesto-P-2026-0001.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")

    log = open(r.log, encoding="utf-8").read()
    assert "### 14:32 · Diseño -> Presupuestos (traspaso)" in log
    assert "**Motivo:** Diseño listo para presupuestar" in log
    # La fase siguiente (Producción) queda como pendiente, no se ejecuta sola.
    assert any("Producción" in p for p in r.pendientes)


# --- Confirmación humana ---

def test_sin_confirmacion_no_se_envia_nada(config):
    orq, confirmador = orquestador(config, respuestas=False)
    r = orq.atender(PETICION, cliente=CLIENTE, trabajo_id="T-2")

    pregunta = confirmador.preguntas[0]
    assert pregunta.accion.tipo == "enviar_email"
    assert pregunta.accion.destinatario == CLIENTE["email"]
    assert not (config.bandeja_salida / "enviar_email").exists()
    exp = Expediente.abrir("T-2", config.expedientes_dir).leer()
    assert exp["seguimiento"]["estado"] == "pendiente de envío (no confirmado)"
    log = open(r.log, encoding="utf-8").read()
    assert "(confirmación pedida)" in log and "**No** confirmado" in log


def test_con_confirmacion_se_ejecuta_y_registra(config):
    orq, _ = orquestador(config, respuestas={"enviar_email": True})
    r = orq.atender(PETICION, cliente=CLIENTE, trabajo_id="T-3")

    enviados = list((config.bandeja_salida / "enviar_email").glob("T-3_*.json"))
    assert len(enviados) == 1
    exp = Expediente.abrir("T-3", config.expedientes_dir).leer()
    assert exp["seguimiento"] == {**exp["seguimiento"], "estado": "enviado", "enviado_el": "2026-11-16"}
    log = open(r.log, encoding="utf-8").read()
    assert "**Sí**, confirmado." in log and "> Herramienta: enviar_email -> OK (SIMULADO" in log


def test_traspaso_a_produccion_espera_aprobacion(config):
    orq, _ = orquestador(config, respuestas={"enviar_email": True, "aprobar_traspaso": False})
    r = orq.atender(PETICION + ", hasta la factura", cliente=CLIENTE, trabajo_id="T-4")
    estados = {p.agente: p.estado for p in r.plan.pasos}
    assert r.estado == "en espera de aprobación"
    assert estados["produccion"] == "en espera" and estados["administrativo"] == "pendiente"


def test_flujo_completo_hasta_factura(config):
    orq, confirmador = orquestador(config, respuestas=True)
    r = orq.atender(PETICION + ", hasta la factura", cliente=CLIENTE, trabajo_id="T-5")
    assert r.estado == "completado"
    tipos = [p.accion.tipo for p in confirmador.preguntas]
    assert tipos == ["enviar_email", "aprobar_traspaso", "emitir_factura"]
    exp = Expediente.abrir("T-5", config.expedientes_dir).leer()
    assert exp["facturas"]["anticipo"]["importe"] == 367.0


# --- Log .md y privacidad ---

def test_log_md_con_cabecera_indice_y_datos_enmascarados(config):
    orq, _ = orquestador(config, respuestas=True)
    r = orq.atender(PETICION, cliente=CLIENTE, trabajo_id="T-6")

    assert r.log.endswith("2026-11-16_T-6.md")
    log = open(r.log, encoding="utf-8").read()
    for linea in ("| Trabajo | T-6 |", "| Cliente | C-014 |", "| Agentes implicados | Diseño, Presupuestos",
                  "| Estado final | completado |", "### 14:32 · Usuario -> Orquestador",
                  "> Herramienta: generar_pdf -> OK (presupuesto-P-2026-0001.pdf)"):
        assert linea in log
    assert "ana.perez@example.com" not in log and "a***@***" in log
    assert "555 0199" not in log
    resumen = (config.expedientes_dir / "T-6" / "resumen.md").read_text(encoding="utf-8")
    assert "ana.perez@example.com" not in resumen and "[tel. ***99]" in resumen
    indice = (config.logs_dir / "INDEX.md").read_text(encoding="utf-8")
    assert "[T-6](conversaciones/2026-11-16_T-6.md)" in indice


def test_registro_desactivado_no_escribe(config, monkeypatch):
    monkeypatch.setenv("AGENTES_LOG_ACTIVO", "false")
    orq, _ = orquestador(config)
    r = orq.atender(PETICION, trabajo_id="T-7")
    assert r.log is None and not config.logs_dir.exists()


def test_enmascarar():
    texto = ("Email ana.perez@example.com, tel +58 412 555 0199, IBAN ES91 2100 0418 4502 0005 1332, "
             "NIF 12345678Z, clave gsk_abcdefghijklmnopqrstuv, api_key=xyz123")
    oculto = enmascarar(texto)
    for dato in ("ana.perez", "412 555", "2100 0418", "12345678Z", "gsk_abc", "xyz123"):
        assert dato not in oculto
    intacto = "Presupuesto P-2026-0001 del 2026-11-16: 2400 × 2000 mm, total 734.0 USD"
    assert enmascarar(intacto) == intacto


# --- Reglas del equipo ---

def test_un_agente_no_escribe_en_secciones_ajenas(tmp_path):
    exp = Expediente("T-8", tmp_path)
    exp.escribir("diseno", "diseno", {"tipo": "armario"})
    with pytest.raises(ConflictoPropiedad):
        exp.escribir("diseno", "presupuesto", {"total": 1})


def test_agente_desactivado_no_recibe_trabajo(config):
    config.agentes["produccion"]["activo"] = False
    orq, _ = orquestador(config, respuestas=True)
    r = orq.atender(PETICION + ", hasta la factura", cliente=CLIENTE, trabajo_id="T-9")
    estados = {p.agente: p.estado for p in r.plan.pasos}
    assert estados["produccion"] == "omitido" and estados["inventario"] == "pendiente"
    assert any("desactivado" in p for p in r.pendientes)
    assert "Producción está desactivado y no recibe trabajo" in open(r.log, encoding="utf-8").read()


def test_limite_de_pasos(config):
    config.orquestador["max_pasos"] = 1
    orq, _ = orquestador(config)
    r = orq.atender(PETICION, trabajo_id="T-10")
    assert r.estado.startswith("detenido") and r.plan.pasos[1].estado == "pendiente"


def test_flujo_seguimiento_presupuestos_a_marketing(config):
    for trabajo, dias in (("T-A", 20), ("T-B", 8)):
        exp = Expediente(trabajo, config.expedientes_dir)
        exp.escribir("presupuestos", "cliente", {"alias": trabajo, "email": f"{trabajo.lower()}@example.com"})
        exp.escribir("presupuestos", "presupuesto", {"numero": f"P-{trabajo}"})
        enviado = (date(2026, 11, 16) - timedelta(days=dias)).isoformat()
        exp.escribir("presupuestos", "seguimiento", {"estado": "enviado", "enviado_el": enviado})
        exp.guardar()
    orq, confirmador = orquestador(config)
    r = orq.atender("Seguimiento de presupuestos sin respuesta", trabajo_id="T-11")

    assert [p.estado for p in r.plan.pasos] == ["hecho", "hecho"]
    assert [p.accion.descripcion for p in confirmador.preguntas][0].startswith("Recordatorio del presupuesto P-T-B")
    marketing = Expediente.abrir("T-11", config.expedientes_dir).leer("marketing")
    assert [c["numero"] for c in marketing["seguimiento"]] == ["P-T-A"]


def test_flujo_stock_bajo_propone_pedido(config):
    orq, confirmador = orquestador(config)
    r = orq.atender("Revisa el stock bajo y prepara la reposición", trabajo_id="T-12")
    compras = Expediente.abrir("T-12", config.expedientes_dir).leer("compras")
    assert [l["material"] for l in compras["propuesta"]] == ["nogal"]
    assert confirmador.preguntas[0].accion.tipo == "hacer_pedido"
    assert not (config.bandeja_salida / "hacer_pedido").exists()
    assert r.estado == "completado"


def test_vista_web_de_logs_desactivada_por_defecto():
    from fastapi.testclient import TestClient

    from carpinteria.api import app

    assert TestClient(app).get("/agentes/logs").status_code == 404


def test_vista_web_de_logs_en_local(config, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from carpinteria.api import app

    orq, _ = orquestador(config)
    orq.atender(PETICION, cliente=CLIENTE, trabajo_id="T-13")
    monkeypatch.setenv("AGENTES_LOGS_WEB", "true")
    monkeypatch.setenv("AGENTES_LOGS_DIR", str(config.logs_dir))
    http = TestClient(app)
    assert "T-13" in http.get("/agentes/logs").text
    pagina = http.get("/agentes/logs/T-13")
    assert pagina.status_code == 200 and "ana.perez" not in pagina.text
    assert json.dumps("Diseño")[1:-1] in pagina.text or "Diseño" in pagina.text
