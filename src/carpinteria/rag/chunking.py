"""Trocea un documento en fragmentos (chunks) siguiendo sus encabezados.

Cada sección de Markdown (#, ##, ###...) es una unidad de sentido, así que se
corta primero por ahí. Una sección larga se reparte en varios fragmentos de
unos RAG_CHUNK_TOKENS tokens, repitiendo unas pocas palabras entre uno y el
siguiente (solape) para no perder la frase que cae justo en el corte.
"""

import re
from dataclasses import dataclass
from pathlib import PurePath

from .. import config

# No usamos el tokenizador del modelo (obligaría a cargarlo): en español un token
# viene a ser 3/4 de palabra, y para decidir dónde cortar esa aproximación basta.
TOKENS_POR_PALABRA = 1.3
_ENCABEZADO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


@dataclass
class Fragmento:
    seccion: str  # ruta de encabezados, p. ej. "Barnices > Exterior"
    texto: str


def contar_tokens(texto: str) -> int:
    return round(len(texto.split()) * TOKENS_POR_PALABRA)


def _titulo_por_defecto(nombre: str) -> str:
    return PurePath(nombre).stem.replace("_", " ").replace("-", " ").strip().capitalize() or nombre


def _secciones(texto: str) -> tuple[str | None, list[tuple[str, str]]]:
    """Separa el texto en (título del documento, [(sección, cuerpo), ...])."""
    titulo: str | None = None
    ruta: list[tuple[int, str]] = []  # encabezados abiertos: (nivel, texto)
    secciones: list[tuple[str, list[str]]] = [("", [])]
    for linea in texto.splitlines():
        encabezado = _ENCABEZADO.match(linea)
        if not encabezado:
            secciones[-1][1].append(linea)
            continue
        nivel, nombre = len(encabezado.group(1)), encabezado.group(2).strip()
        if nivel == 1 and titulo is None:
            titulo = nombre  # el primer "# ..." es el título, no una sección
            continue
        ruta = [(n, t) for n, t in ruta if n < nivel] + [(nivel, nombre)]
        secciones.append((" > ".join(t for _, t in ruta), []))
    return titulo, [(seccion, "\n".join(lineas).strip()) for seccion, lineas in secciones]


def _partir(cuerpo: str, max_palabras: int, solape: int) -> list[str]:
    """Agrupa párrafos hasta llenar un fragmento; el siguiente empieza con la cola del anterior."""
    trozos: list[str] = []
    actual: list[str] = []
    palabras_actual = 0

    def cerrar() -> str:
        nonlocal actual, palabras_actual
        trozo = "\n\n".join(actual)
        trozos.append(trozo)
        actual, palabras_actual = [], 0
        return trozo

    for parrafo in (p.strip() for p in re.split(r"\n\s*\n", cuerpo)):
        if not parrafo:
            continue
        palabras = parrafo.split()
        if len(palabras) > max_palabras:  # párrafo enorme: ventanas deslizantes de palabras
            if actual:
                cerrar()
            paso = max(1, max_palabras - solape)
            for inicio in range(0, len(palabras), paso):
                trozos.append(" ".join(palabras[inicio:inicio + max_palabras]))
                if inicio + max_palabras >= len(palabras):
                    break
            continue
        if actual and palabras_actual + len(palabras) > max_palabras:
            cola = cerrar().split()[-solape:] if solape else []
            if cola:
                actual, palabras_actual = [" ".join(cola)], len(cola)
        actual.append(parrafo)
        palabras_actual += len(palabras)
    if actual:
        cerrar()
    return trozos


def trocear(texto: str, nombre: str, max_tokens: int | None = None,
            solape_tokens: int | None = None) -> tuple[str, list[Fragmento]]:
    """Devuelve (título, fragmentos) de un documento .md o de texto plano."""
    max_tokens = max_tokens or config.RAG_CHUNK_TOKENS
    solape_tokens = config.RAG_CHUNK_SOLAPE if solape_tokens is None else solape_tokens
    max_palabras = max(20, int(max_tokens / TOKENS_POR_PALABRA))
    solape = min(int(solape_tokens / TOKENS_POR_PALABRA), max_palabras // 2)

    titulo, secciones = _secciones(texto.replace("\r\n", "\n"))
    fragmentos: list[Fragmento] = []
    grupo: list[tuple[str, str]] = []  # secciones cortas seguidas que caben juntas en un fragmento

    def cerrar_grupo() -> None:
        if grupo:
            nombres = [seccion for seccion, _ in grupo if seccion]
            # Cada sección conserva su encabezado dentro del texto, para no perder de qué habla.
            cuerpos = [f"{seccion.split(' > ')[-1]}\n{cuerpo}" if seccion and len(grupo) > 1 else cuerpo
                       for seccion, cuerpo in grupo]
            fragmentos.append(Fragmento(" / ".join(nombres), "\n\n".join(cuerpos)))
            grupo.clear()

    for seccion, cuerpo in secciones:
        if not cuerpo:
            continue
        palabras = len(cuerpo.split())
        if palabras > max_palabras:  # sección larga: se reparte ella sola en varios fragmentos
            cerrar_grupo()
            fragmentos.extend(Fragmento(seccion, trozo) for trozo in _partir(cuerpo, max_palabras, solape))
            continue
        if sum(len(c.split()) for _, c in grupo) + palabras > max_palabras:
            cerrar_grupo()
        grupo.append((seccion, cuerpo))
    cerrar_grupo()
    return titulo or _titulo_por_defecto(nombre), fragmentos
