"""Registro de los 7 agentes del equipo."""

from .diseno import AgenteDiseno
from .esqueletos import (AgenteAdministrativo, AgenteInventario, AgenteMarketing, AgenteProduccion,
                         AgentePublicidad)
from .presupuestos import AgentePresupuestos

REGISTRO = {
    clase.nombre: clase
    for clase in (AgenteDiseno, AgentePresupuestos, AgenteProduccion, AgenteInventario,
                  AgenteAdministrativo, AgenteMarketing, AgentePublicidad)
}
