"""Búsqueda híbrida: el refuerzo léxico reordena, pero el umbral sigue siendo el del coseno."""

import numpy as np

from carpinteria.admin.modelos import ChunkConocimiento, DocumentoConocimiento
from carpinteria.rag import almacen


def _guardar(db, textos_y_vectores):
    doc = DocumentoConocimiento(ruta="doc.md", titulo="Doc", hash_contenido="x" * 64, modelo="m",
                                num_chunks=len(textos_y_vectores))
    db.add(doc)
    db.flush()
    for orden, (texto, vector) in enumerate(textos_y_vectores):
        db.add(ChunkConocimiento(documento_id=doc.id, orden=orden, seccion="", texto=texto,
                                 hash_contenido="y" * 64, embedding=almacen.a_bytes(np.array(vector))))
    db.commit()


def test_raices_ignora_acentos_plurales_y_palabras_vacias():
    assert almacen.raices("¿Qué barnices tienen para los muebles?") == {"barni", "muebl"}
    assert almacen.raices("Barnizado del mueble") == {"barni", "muebl"}


def test_el_refuerzo_lexico_sube_al_fragmento_que_nombra_lo_que_se_pregunta(db):
    # El vector prefiere el primer fragmento por poco; el segundo es el que habla de MDF.
    _guardar(db, [("Los barnices al agua secan rápido", [1.0, 0.0]),
                  ("El MDF no tolera la humedad", [0.9, 0.4359])])
    consulta = np.array([1.0, 0.0], dtype=np.float32)

    solo_vector = almacen.buscar_similares(db, consulta, "m", k=2)
    hibrida = almacen.buscar_similares(db, consulta, "m", k=2, consulta="¿el mdf aguanta la humedad?", peso_lexico=0.2)

    assert solo_vector[0].texto.startswith("Los barnices") and solo_vector[0].puntuacion == solo_vector[0].similitud
    assert hibrida[0].texto.startswith("El MDF")
    assert hibrida[0].similitud == 0.9 and hibrida[0].puntuacion > hibrida[1].puntuacion


def test_el_refuerzo_lexico_no_salva_a_un_fragmento_bajo_el_umbral(db):
    _guardar(db, [("garantía garantía garantía", [0.1, 0.995])])
    consulta = np.array([1.0, 0.0], dtype=np.float32)
    assert almacen.buscar_similares(db, consulta, "m", k=4, umbral=0.35, consulta="garantía", peso_lexico=5) == []
