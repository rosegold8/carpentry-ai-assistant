"""Generador mínimo de PDF (texto y líneas, Helvetica, A4) sin dependencias externas."""

from pathlib import Path

ANCHO, ALTO = 595.28, 841.89  # A4 en puntos


def _cadena(texto: str) -> bytes:
    datos = texto.encode("cp1252", "replace")
    return b"(" + datos.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


class DocumentoPDF:
    """Coordenadas en puntos desde la esquina superior izquierda."""

    def __init__(self):
        self.paginas: list[list[bytes]] = [[]]

    def nueva_pagina(self) -> None:
        self.paginas.append([])

    def texto(self, x: float, y: float, texto: str, tam: float = 10, negrita: bool = False, gris: float = 0) -> None:
        fuente = b"/F2" if negrita else b"/F1"
        self.paginas[-1].append(
            b"BT %s %.2f Tf %.3f g %.2f %.2f Td %s Tj ET" % (fuente, tam, gris, x, ALTO - y, _cadena(texto))
        )

    def linea(self, x1: float, y1: float, x2: float, y2: float, grosor: float = 0.5, gris: float = 0) -> None:
        self.paginas[-1].append(
            b"%.2f w %.3f G %.2f %.2f m %.2f %.2f l S" % (grosor, gris, x1, ALTO - y1, x2, ALTO - y2)
        )

    def guardar(self, ruta: Path) -> Path:
        objetos: list[bytes] = []
        n_paginas = len(self.paginas)
        kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(n_paginas)).encode()
        objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objetos.append(b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % n_paginas)
        objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        for i, ops in enumerate(self.paginas):
            contenido = b"\n".join(ops)
            objetos.append(
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] "
                b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % (ANCHO, ALTO, 6 + 2 * i)
            )
            objetos.append(b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream")

        salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        posiciones = []
        for n, obj in enumerate(objetos, start=1):
            posiciones.append(len(salida))
            salida += b"%d 0 obj\n" % n + obj + b"\nendobj\n"
        inicio_xref = len(salida)
        salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
        for p in posiciones:
            salida += b"%010d 00000 n \n" % p
        salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, inicio_xref)

        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(bytes(salida))
        return ruta
