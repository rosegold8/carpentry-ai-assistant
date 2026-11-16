"""Base de conocimiento (RAG): embeddings locales, fragmentos en la BD y búsqueda por similitud.

Aporta al asistente contexto cualitativo (materiales, acabados, plazos, garantías,
cuidados, preguntas frecuentes). Los precios NUNCA salen de aquí: siguen saliendo
de `herramientas.calcular_precio`.
"""
