"""Fase 1 del RAG: embedder de pruebas y búsqueda por similitud sobre la BD."""

import numpy as np

from carpinteria.admin.modelos import ChunkConocimiento, DocumentoConocimiento
from carpinteria.rag import almacen
from carpinteria.rag.embedder import FakeEmbedder, obtener_embedder


def _guardar(db, embedder, ruta, textos, modelo=None):
    doc = DocumentoConocimiento(ruta=ruta, titulo=ruta, hash_contenido="x" * 64,
                                modelo=modelo or embedder.nombre, num_chunks=len(textos))
    db.add(doc)
    db.flush()
    for orden, (texto, vector) in enumerate(zip(textos, embedder.embed(textos))):
        db.add(ChunkConocimiento(documento_id=doc.id, orden=orden, seccion="", texto=texto,
                                 hash_contenido="y" * 64, embedding=almacen.a_bytes(vector)))
    db.commit()


def test_fake_embedder_es_determinista_y_normalizado():
    embedder = FakeEmbedder()
    a, b = embedder.embed(["Garantía de los muebles", "garantia de los MUEBLES"])
    assert a.dtype == np.float32 and a.shape == (embedder.dim,)
    assert np.allclose(a, b)  # ni acentos ni mayúsculas cambian el vector
    assert np.isclose(np.linalg.norm(a), 1.0)
    assert np.allclose(a, FakeEmbedder().embed(["Garantía de los muebles"])[0])


def test_fake_embedder_texto_vacio_no_falla():
    assert not FakeEmbedder().embed([""]).any()


def test_el_modelo_real_no_se_carga_al_crear_el_embedder(monkeypatch):
    # El embedder por defecto es perezoso: crear la app o importar el RAG no descarga nada.
    obtener_embedder.cache_clear()
    embedder = obtener_embedder()
    assert embedder.nombre.startswith("sentence-transformers/") and embedder._modelo is None
    obtener_embedder.cache_clear()


def test_el_vector_sobrevive_al_viaje_por_la_bd(db):
    embedder = FakeEmbedder()
    _guardar(db, embedder, "a.md", ["barniz mate para exterior"])
    guardado = db.query(ChunkConocimiento).one().embedding
    assert np.array_equal(almacen.a_vector(guardado), embedder.embed(["barniz mate para exterior"])[0])


def test_busqueda_ordena_por_similitud(db):
    embedder = FakeEmbedder()
    _guardar(db, embedder, "maderas.md", ["El roble es una madera dura y resistente",
                                          "El pino es una madera blanda y ligera"])
    _guardar(db, embedder, "garantia.md", ["La garantía cubre defectos de fabricación"])

    consulta = embedder.embed(["¿qué cubre la garantía?"])[0]
    resultados = almacen.buscar_similares(db, consulta, embedder.nombre, k=3)

    assert resultados[0].fuente == "garantia.md"
    assert [r.puntuacion for r in resultados] == sorted((r.puntuacion for r in resultados), reverse=True)
    assert len(almacen.buscar_similares(db, consulta, embedder.nombre, k=1)) == 1


def test_busqueda_descarta_lo_que_no_llega_al_umbral(db):
    embedder = FakeEmbedder()
    _guardar(db, embedder, "maderas.md", ["El roble es una madera dura", "Horario del taller"])

    consulta = embedder.embed(["madera de roble"])[0]
    resultados = almacen.buscar_similares(db, consulta, embedder.nombre, k=4, umbral=0.3)

    assert [r.texto for r in resultados] == ["El roble es una madera dura"]
    assert almacen.buscar_similares(db, embedder.embed(["tornillos"])[0], embedder.nombre, k=4, umbral=0.3) == []


def test_busqueda_ignora_fragmentos_de_otro_modelo(db):
    embedder = FakeEmbedder()
    _guardar(db, embedder, "viejo.md", ["madera de roble"], modelo="otro-modelo")
    assert almacen.buscar_similares(db, embedder.embed(["madera de roble"])[0], embedder.nombre, k=4) == []


def test_busqueda_sin_documentos(db):
    assert almacen.buscar_similares(db, FakeEmbedder().embed(["hola"])[0], "fake", k=4) == []
