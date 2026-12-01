"""Fase 2 del RAG: troceado por encabezados e ingesta incremental."""

import pytest

from carpinteria import config
from carpinteria.admin.modelos import ChunkConocimiento, DocumentoConocimiento
from carpinteria.rag.chunking import contar_tokens, trocear
from carpinteria.rag.ingesta import reindexar

DOC = """# Acabados y barnices

Texto de introducción sobre los acabados que aplicamos en el taller a cada mueble.

## Barnices

### Interior
Barniz al agua, sin olor, pensado para los muebles de interior de la casa.

### Exterior
Barniz marino con filtro solar para muebles que van a estar al aire libre.

## Aceites
Aceite de linaza para tablas de cocina y otras piezas en contacto con alimentos.
"""


@pytest.fixture(autouse=True)
def fragmentos_pequenos(monkeypatch):
    monkeypatch.setattr(config, "RAG_CHUNK_TOKENS", 26)  # 20 palabras por fragmento: cada sección de DOC va aparte


class EmbedderEspia:
    """FakeEmbedder que apunta cuántos textos le piden vectorizar."""

    def __init__(self, base):
        self._base, self.nombre, self.textos = base, base.nombre, []

    def embed(self, textos):
        self.textos.extend(textos)
        return self._base.embed(textos)


# --- Chunking ---

def test_trocear_separa_por_encabezados_y_guarda_la_ruta_de_seccion():
    titulo, fragmentos = trocear(DOC, "acabados.md")

    assert titulo == "Acabados y barnices"
    assert [f.seccion for f in fragmentos] == ["", "Barnices > Interior", "Barnices > Exterior", "Aceites"]
    assert fragmentos[2].texto == "Barniz marino con filtro solar para muebles que van a estar al aire libre."
    assert all("#" not in f.texto for f in fragmentos)


def test_trocear_agrupa_secciones_cortas_hasta_llenar_el_fragmento():
    # Con sitio de sobra, las secciones pequeñas viajan juntas y cada una conserva su encabezado.
    _, fragmentos = trocear(DOC, "acabados.md", max_tokens=400)

    assert len(fragmentos) == 1
    assert fragmentos[0].seccion == "Barnices > Interior / Barnices > Exterior / Aceites"
    assert "Exterior\nBarniz marino" in fragmentos[0].texto and "Aceites\nAceite de linaza" in fragmentos[0].texto
    # Con sitio para dos secciones, se agrupan de dos en dos.
    _, pares = trocear(DOC, "acabados.md", max_tokens=40)
    assert [f.seccion for f in pares] == ["Barnices > Interior", "Barnices > Exterior / Aceites"]


def test_trocear_sin_encabezados_usa_el_nombre_como_titulo():
    titulo, fragmentos = trocear("Un párrafo.\n\nOtro párrafo.", "cuidado_de-muebles.txt")
    assert titulo == "Cuidado de muebles"
    assert len(fragmentos) == 1 and fragmentos[0].seccion == ""


def test_trocear_respeta_el_tamano_y_solapa():
    parrafos = "\n\n".join(" ".join(f"p{n}w{i}" for i in range(50)) for n in range(6))  # 6 párrafos de 50 palabras
    _, fragmentos = trocear(f"## Larga\n{parrafos}", "x.md", max_tokens=160, solape_tokens=13)

    assert len(fragmentos) > 1
    assert all(f.seccion == "Larga" for f in fragmentos)
    assert all(contar_tokens(f.texto) <= 160 + 13 for f in fragmentos)
    # El segundo fragmento empieza con las últimas palabras del primero.
    cola = fragmentos[0].texto.split()[-10:]
    assert fragmentos[1].texto.split()[:10] == cola
    # No se pierde ninguna palabra por el camino.
    assert {p for f in fragmentos for p in f.texto.split()} == set(parrafos.split())


def test_trocear_parte_un_parrafo_gigante():
    texto = " ".join(f"w{i}" for i in range(500))
    _, fragmentos = trocear(texto, "x.txt", max_tokens=130, solape_tokens=13)

    assert len(fragmentos) >= 5
    assert all(len(f.texto.split()) <= 100 for f in fragmentos)
    assert {p for f in fragmentos for p in f.texto.split()} == set(texto.split())


def test_trocear_documento_vacio():
    assert trocear("", "vacio.md") == ("Vacio", [])
    assert trocear("# Solo título\n\n## Sección sin texto\n", "x.md") == ("Solo título", [])


# --- Ingesta incremental ---

def test_alta_indexa_md_y_txt_e_ignora_lo_demas(db, conocimiento):
    (conocimiento.carpeta / "acabados.md").write_text(DOC, encoding="utf-8")
    (conocimiento.carpeta / "faq.txt").write_text("¿Hacen envíos? Sí, dentro de la ciudad.", encoding="utf-8")
    (conocimiento.carpeta / "foto.png").write_bytes(b"\x89PNG")
    (conocimiento.carpeta / ".oculto.md").write_text("no", encoding="utf-8")

    resumen = reindexar(db)

    assert resumen.nuevos == ["acabados.md", "faq.txt"] and not resumen.errores
    doc = db.query(DocumentoConocimiento).filter_by(ruta="acabados.md").one()
    assert doc.titulo == "Acabados y barnices" and doc.num_chunks == 4 and doc.modelo == "fake"
    assert len(doc.hash_contenido) == 64 and doc.tamano_bytes > 0
    chunks = db.query(ChunkConocimiento).filter_by(documento_id=doc.id).order_by(ChunkConocimiento.orden).all()
    assert [c.seccion for c in chunks][1] == "Barnices > Interior"
    assert all(len(c.hash_contenido) == 64 and len(c.embedding) == 256 * 4 for c in chunks)


def test_sin_cambios_no_vuelve_a_vectorizar(db, conocimiento):
    (conocimiento.carpeta / "acabados.md").write_text(DOC, encoding="utf-8")
    reindexar(db)
    espia = EmbedderEspia(conocimiento.embedder)

    resumen = reindexar(db, embedder=espia)

    assert resumen.sin_cambios == ["acabados.md"] and resumen.vectores_calculados == 0
    assert espia.textos == []


def test_modificacion_solo_vectoriza_los_fragmentos_que_cambian(db, conocimiento):
    archivo = conocimiento.carpeta / "acabados.md"
    archivo.write_text(DOC, encoding="utf-8")
    reindexar(db)
    espia = EmbedderEspia(conocimiento.embedder)

    archivo.write_text(DOC.replace("Aceite de linaza", "Aceite de tung"), encoding="utf-8")
    resumen = reindexar(db, embedder=espia)

    assert resumen.actualizados == ["acabados.md"] and resumen.vectores_calculados == 1
    assert len(espia.textos) == 1 and "tung" in espia.textos[0]
    textos = [c.texto for c in db.query(ChunkConocimiento)]
    assert len(textos) == 4 and any("tung" in t for t in textos) and not any("linaza" in t for t in textos)
    assert db.query(DocumentoConocimiento).count() == 1


def test_borrado_elimina_documento_y_fragmentos(db, conocimiento):
    (conocimiento.carpeta / "acabados.md").write_text(DOC, encoding="utf-8")
    (conocimiento.carpeta / "faq.txt").write_text("Preguntas frecuentes.", encoding="utf-8")
    reindexar(db)

    (conocimiento.carpeta / "acabados.md").unlink()
    resumen = reindexar(db)

    assert resumen.eliminados == ["acabados.md"] and resumen.sin_cambios == ["faq.txt"]
    assert [d.ruta for d in db.query(DocumentoConocimiento)] == ["faq.txt"]
    assert db.query(ChunkConocimiento).count() == 1


def test_cambiar_de_modelo_reindexa_todo(db, conocimiento):
    (conocimiento.carpeta / "acabados.md").write_text(DOC, encoding="utf-8")
    reindexar(db)
    otro = EmbedderEspia(conocimiento.embedder)
    otro.nombre = "otro-modelo"

    resumen = reindexar(db, embedder=otro)

    assert resumen.actualizados == ["acabados.md"] and len(otro.textos) == 4
    assert db.query(DocumentoConocimiento).one().modelo == "otro-modelo"


def test_un_archivo_danado_no_impide_indexar_los_demas(db, conocimiento):
    (conocimiento.carpeta / "roto.pdf").write_bytes(b"esto no es un PDF")
    (conocimiento.carpeta / "faq.txt").write_text("Preguntas frecuentes.", encoding="utf-8")

    resumen = reindexar(db)

    assert list(resumen.errores) == ["roto.pdf"] and resumen.nuevos == ["faq.txt"]
    assert [d.ruta for d in db.query(DocumentoConocimiento)] == ["faq.txt"]


def test_carpeta_inexistente_deja_el_indice_vacio(db, conocimiento):
    (conocimiento.carpeta / "faq.txt").write_text("Preguntas frecuentes.", encoding="utf-8")
    reindexar(db)

    resumen = reindexar(db, carpeta=conocimiento.carpeta / "no-existe")

    assert resumen.eliminados == ["faq.txt"] and db.query(ChunkConocimiento).count() == 0
