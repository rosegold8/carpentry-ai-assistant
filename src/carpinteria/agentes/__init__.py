"""Equipo de agentes del taller: orquestador, expediente compartido, traspasos y registro .md.

Uso rápido:
    from carpinteria.agentes import Orquestador
    resultado = Orquestador().atender("armario de 2,4 m con 3 puertas")
"""

from .orquestador import Orquestador

__all__ = ["Orquestador"]
