"""Interpreta peticiones como "armario de 2,4 m con 3 puertas" sin necesidad de IA.

Devuelve tipo de mueble, medidas en metros, puertas, cajones, material y si
pide puertas correderas. Lo que no aparece queda en None (el agente decide
el valor por defecto y lo anota como supuesto).
"""

import re
import unicodedata

TIPOS = {
    "armario": ("armario", "closet", "ropero", "vestidor", "guardarropa"),
    "librero": ("librero", "estanteria", "biblioteca", "repisa"),
    "escritorio": ("escritorio",),
    "mesa": ("mesa",),
    "cama": ("cama",),
    "cocina": ("cocina",),
    "cajonera": ("cajonera", "comoda"),
    "puerta": ("puerta",),  # singular: "3 puertas" no convierte el pedido en una puerta
}
MATERIALES = ("pino", "cedro", "roble", "nogal", "mdf", "melamina", "mdp", "contrachapado")
NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6}

_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIDAD = r"\s*(mm|cm|m)?\b"
_POR = r"\s*(?:x|×|por)\s*"
_TRIPLE = re.compile(_NUM + _UNIDAD + _POR + _NUM + _UNIDAD + rf"(?:{_POR}" + _NUM + _UNIDAD + ")?")
_ETIQUETA_DESPUES = re.compile(_NUM + _UNIDAD + r"\s*de\s*(ancho|alto|altura|fondo|profundidad|largo)")
_ETIQUETA_ANTES = re.compile(r"(ancho|alto|altura|fondo|profundidad|largo)\s*(?:de\s*)?" + _NUM + _UNIDAD)
_SUELTA = re.compile(_NUM + r"\s*(mm|cm|m)\b")
_CANTIDAD = r"(\d+|un|una|uno|dos|tres|cuatro|cinco|seis)\s+"

EJES = {"ancho": "ancho", "largo": "ancho", "alto": "alto", "altura": "alto", "fondo": "fondo", "profundidad": "fondo"}


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


def a_metros(valor: str, unidad: str | None) -> float:
    numero = float(valor.replace(",", "."))
    if unidad == "mm":
        return round(numero / 1000, 3)
    if unidad == "cm" or (unidad is None and numero > 10):
        return round(numero / 100, 3)
    return round(numero, 3)


def _contar(texto: str, palabra: str) -> int | None:
    m = re.search(_CANTIDAD + palabra, texto)
    if not m:
        return None
    return NUMEROS.get(m.group(1)) or int(m.group(1))


def interpretar(peticion: str) -> dict:
    t = normalizar(peticion)

    tipo, posicion = None, len(t) + 1
    for nombre, palabras in TIPOS.items():
        for palabra in palabras:
            m = re.search(rf"\b{palabra}\b", t)
            if m and m.start() < posicion:
                tipo, posicion = nombre, m.start()

    medidas: dict[str, float | None] = {"ancho": None, "alto": None, "fondo": None}
    for m in _ETIQUETA_DESPUES.finditer(t):
        medidas[EJES[m.group(3)]] = a_metros(m.group(1), m.group(2))
    for m in _ETIQUETA_ANTES.finditer(t):
        medidas[EJES[m.group(1)]] = a_metros(m.group(2), m.group(3))
    if not any(medidas.values()):
        triple = _TRIPLE.search(t)
        if triple:
            g = triple.groups()
            unidad_comun = g[5] or g[3] or g[1]
            medidas["ancho"] = a_metros(g[0], g[1] or unidad_comun)
            medidas["alto"] = a_metros(g[2], g[3] or unidad_comun)
            if g[4]:
                medidas["fondo"] = a_metros(g[4], g[5] or unidad_comun)
        else:
            suelta = _SUELTA.search(t)
            if suelta:
                medidas["ancho"] = a_metros(suelta.group(1), suelta.group(2))

    material = next((mat for mat in MATERIALES if re.search(rf"\b{mat}\b", t)), None)
    return {
        "tipo": tipo,
        **{f"{eje}_m": valor for eje, valor in medidas.items()},
        "puertas": _contar(t, "puertas?"),
        "cajones": _contar(t, "cajon(?:es)?"),
        "repisas": _contar(t, "repisas?"),
        "correderas": bool(re.search(r"\bcorre(?:dera|diza)s?\b", t)),
        "material": material,
    }
