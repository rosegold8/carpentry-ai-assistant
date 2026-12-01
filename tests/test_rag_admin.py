"""Fase 4 del RAG: sección «Base de conocimiento» del panel /admin."""

import pytest
from fastapi.testclient import TestClient

from carpinteria import config
from carpinteria.admin.modelos import ChunkConocimiento, ConsultaConocimiento, DocumentoConocimiento
from carpinteria.api import app
from carpinteria.herramientas import ejecutar_herramienta
from carpinteria.rag.ingesta import reindexar

GARANTIA = "# Garantía\n\n## Qué cubre\nLa garantía cubre defectos de fabricación durante doce meses.\n"


def _subir(nav, nombre, contenido, tipo="text/markdown"):
    return nav.post("/admin/conocimiento/subir", files={"archivo": (nombre, contenido, tipo)})


# --- Autenticación: igual que el resto del panel ---

@pytest.mark.parametrize("metodo, ruta", [
    ("get", "/admin/conocimiento"),
    ("post", "/admin/conocimiento/subir"),
    ("post", "/admin/conocimiento/reindexar"),
    ("post", "/admin/conocimiento/borrar"),
])
def test_sin_sesion_redirige_al_login(db, conocimiento, metodo, ruta):
    r = getattr(TestClient(app), metodo)(ruta, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/login"


def test_post_sin_csrf_devuelve_403(db, conocimiento, entrar):
    nav = entrar()
    for ruta in ("/admin/conocimiento/reindexar", "/admin/conocimiento/borrar"):
        assert nav.http.post(ruta, data={"nombre": "x.md"}, follow_redirects=False).status_code == 403
    r = nav.http.post("/admin/conocimiento/subir", files={"archivo": ("a.md", GARANTIA, "text/markdown")},
                      follow_redirects=False)
    assert r.status_code == 403 and not list(conocimiento.carpeta.iterdir())


def test_rutas_de_conocimiento_fuera_de_docs():
    assert not any("conocimiento" in r for r in TestClient(app).get("/openapi.json").json()["paths"])


# --- Listado, subida, reindexado y borrado ---

def test_pagina_vacia_y_enlace_en_el_menu(db, conocimiento, entrar):
    r = entrar().get("/admin/conocimiento")
    assert r.status_code == 200
    assert "Todavía no hay documentos indexados" in r.text
    assert 'href="/admin/conocimiento" class="activo"' in r.text


def test_subir_indexa_y_lista_el_documento(db, conocimiento, entrar):
    nav = entrar()
    r = _subir(nav, "garantia.md", GARANTIA)

    assert r.status_code == 303 and r.headers["location"].endswith("msg=conocimiento_subido")
    assert (conocimiento.carpeta / "garantia.md").read_text(encoding="utf-8") == GARANTIA
    doc = db.query(DocumentoConocimiento).one()
    assert doc.ruta == "garantia.md" and doc.num_chunks == 1
    pagina = nav.get("/admin/conocimiento?msg=conocimiento_subido").text
    assert "garantia.md" in pagina and "Documento subido e indexado" in pagina


def test_subir_el_mismo_nombre_sustituye_el_documento(db, conocimiento, entrar):
    nav = entrar()
    _subir(nav, "garantia.md", GARANTIA)
    _subir(nav, "garantia.md", GARANTIA.replace("doce", "veinticuatro"))

    assert db.query(DocumentoConocimiento).count() == 1
    assert "veinticuatro" in db.query(ChunkConocimiento).one().texto


@pytest.mark.parametrize("nombre, contenido, msg", [
    ("virus.exe", b"MZ", "conocimiento_tipo"),
    ("falso.pdf", b"esto no es un PDF", "conocimiento_tipo"),
    ("vacio.md", b"   \n", "vacio"),
])
def test_subida_rechazada(db, conocimiento, entrar, nombre, contenido, msg):
    r = _subir(entrar(), nombre, contenido, "application/octet-stream")
    assert r.headers["location"].endswith(f"msg={msg}")
    assert not list(conocimiento.carpeta.iterdir()) and db.query(DocumentoConocimiento).count() == 0


def test_subida_demasiado_grande(db, conocimiento, entrar, monkeypatch):
    monkeypatch.setattr(config, "RAG_MAX_MB", 1)
    r = _subir(entrar(), "enorme.txt", b"a" * (1024 * 1024 + 1), "text/plain")
    assert r.headers["location"].endswith("msg=muy_grande") and not list(conocimiento.carpeta.iterdir())


def test_el_nombre_subido_no_puede_salir_de_la_carpeta(db, conocimiento, entrar):
    r = _subir(entrar(), "../../fuera.md", GARANTIA)
    assert r.headers["location"].endswith("msg=conocimiento_subido")
    assert [a.name for a in conocimiento.carpeta.iterdir()] == ["fuera.md"]
    assert not (conocimiento.carpeta.parent.parent / "fuera.md").exists()


def test_reindexar_recoge_archivos_copiados_a_mano(db, conocimiento, entrar):
    nav = entrar()
    (conocimiento.carpeta / "garantia.md").write_text(GARANTIA, encoding="utf-8")
    assert "sin indexar" in nav.get("/admin/conocimiento").text

    r = nav.post("/admin/conocimiento/reindexar")

    assert r.headers["location"].endswith("msg=conocimiento_reindexado")
    assert db.query(DocumentoConocimiento).one().ruta == "garantia.md"
    assert "sin indexar" not in nav.get("/admin/conocimiento").text


def test_reindexar_avisa_si_un_documento_falla(db, conocimiento, entrar):
    (conocimiento.carpeta / "roto.pdf").write_bytes(b"no es un PDF")
    r = entrar().post("/admin/conocimiento/reindexar")
    assert r.headers["location"].endswith("msg=conocimiento_error")


def test_admin_borra_archivo_e_indice(db, conocimiento, entrar):
    nav = entrar()
    _subir(nav, "garantia.md", GARANTIA)

    r = nav.post("/admin/conocimiento/borrar", {"nombre": "garantia.md"})

    assert r.headers["location"].endswith("msg=conocimiento_borrado")
    assert not (conocimiento.carpeta / "garantia.md").exists()
    assert db.query(DocumentoConocimiento).count() == 0 and db.query(ChunkConocimiento).count() == 0


def test_borrar_no_acepta_rutas_fuera_de_la_carpeta(db, conocimiento, entrar):
    secreto = conocimiento.carpeta.parent / "secreto.md"
    secreto.write_text("no tocar", encoding="utf-8")
    entrar().post("/admin/conocimiento/borrar", {"nombre": "../secreto.md"})
    assert secreto.exists()


def test_editor_sube_pero_no_borra(db, conocimiento, entrar):
    nav = entrar("editor@example.com", "editor")
    assert _subir(nav, "garantia.md", GARANTIA).status_code == 303
    assert nav.post("/admin/conocimiento/borrar", {"nombre": "garantia.md"}).status_code == 403
    assert (conocimiento.carpeta / "garantia.md").exists()
    assert "Borrar" not in nav.get("/admin/conocimiento").text


# --- Campo de prueba e indicadores ---

def test_probar_consulta_muestra_fragmentos_con_puntuacion_y_no_cuenta(db, conocimiento, entrar):
    nav = entrar()
    (conocimiento.carpeta / "garantia.md").write_text(GARANTIA, encoding="utf-8")
    (conocimiento.carpeta / "horario.md").write_text("# Horario\n\nAbrimos de lunes a viernes.", encoding="utf-8")
    reindexar(db)

    pagina = nav.get("/admin/conocimiento", params={"q": "qué cubre la garantía"}).text

    assert "defectos de fabricación" in pagina and "Se envía" in pagina
    assert "Abrimos de lunes a viernes" in pagina and "Bajo el umbral" in pagina  # se ve, pero no llegaría al chat
    assert pagina.index("defectos de fabricación") < pagina.index("Abrimos de lunes a viernes")
    assert db.query(ConsultaConocimiento).count() == 0  # las pruebas del panel no alteran el indicador


def test_indicador_de_consultas_y_porcentaje_sin_resultados(db, conocimiento, entrar):
    nav = entrar()
    (conocimiento.carpeta / "garantia.md").write_text(GARANTIA, encoding="utf-8")
    reindexar(db)
    assert "0 % sin resultados relevantes" in nav.get("/admin").text

    ejecutar_herramienta("search_knowledge_base", {"query": "qué cubre la garantía"})
    for _ in range(3):
        ejecutar_herramienta("search_knowledge_base", {"query": "tapizado de sofás en cuero"})

    inicio = nav.get("/admin").text
    assert "Consultas a la base de conocimiento" in inicio and "75 % sin resultados relevantes" in inicio
    seccion = nav.get("/admin/conocimiento").text
    assert "75 %" in seccion and "tapizado de sofás en cuero" in seccion
