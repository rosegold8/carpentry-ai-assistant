"""Enmascarado de datos sensibles antes de escribir logs o resúmenes .md.

Oculta claves de API, emails, IBAN, NIF/NIE/CIF/cédulas y teléfonos. Las fechas,
medidas y números de presupuesto se dejan tal cual.
"""

import re
from typing import Any

_CLAVES = [
    re.compile(r"\b(?:sk|gsk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"(?i)\b(api[_-]?key|token|password|contraseña|secret)\s*[:=]\s*\S+"),
]
_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
_DOCUMENTOS = [
    re.compile(r"\b\d{8}-?[A-HJ-NP-TV-Z]\b"),          # DNI / NIF
    re.compile(r"\b[XYZ]-?\d{7}-?[A-Z]\b"),            # NIE
    re.compile(r"\b[A-HJNP-SUVW]-?\d{7}-?[0-9A-J]\b"),  # CIF
    re.compile(r"\b[VEJGP]-?\d{6,9}(?:-\d)?\b"),       # cédula / RIF
]
_TELEFONO = re.compile(r"(?<![\w/.-])\+?\d[\d\s().-]{7,}\d(?![\w/])")
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _telefono(m: re.Match) -> str:
    texto = m.group(0)
    digitos = re.sub(r"\D", "", texto)
    if len(digitos) < 9 or _FECHA.match(texto):
        return texto
    return f"[tel. ***{digitos[-2:]}]"


def enmascarar(texto: str) -> str:
    if not texto:
        return texto
    for patron in _CLAVES:
        texto = patron.sub("[clave oculta]", texto)
    texto = _EMAIL.sub(lambda m: f"{m.group(1)}***@***", texto)
    texto = _IBAN.sub(lambda m: "[IBAN ****" + m.group(0).replace(" ", "")[-4:] + "]", texto)
    for patron in _DOCUMENTOS:
        texto = patron.sub("[doc. oculto]", texto)
    return _TELEFONO.sub(_telefono, texto)


def enmascarar_datos(valor: Any) -> Any:
    """Igual que enmascarar() pero recorre dicts y listas."""
    if isinstance(valor, str):
        return enmascarar(valor)
    if isinstance(valor, dict):
        return {k: enmascarar_datos(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [enmascarar_datos(v) for v in valor]
    return valor
