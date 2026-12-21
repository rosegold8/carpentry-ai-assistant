"""PDF del presupuesto con la plantilla «Resumen primero» (formato C, marrón) de DecoJerry.

Se genera en memoria desde el panel (/admin/presupuestos/{id}/pdf): cabecera con listones y
logo, tarjeta con total / anticipo / resto, cliente, tabla de conceptos, condiciones y firmas.
Si hay más conceptos de los que caben, la tabla sigue en páginas nuevas.
"""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from pathlib import Path

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .. import config
from ..catalogo import cargar_catalogo
from .plantillas import fecha, numero

RECURSOS = Path(__file__).parent / "recursos_pdf"
ANCHO, ALTO = A4
MARGEN = 16 * mm

# Paleta del formato C marrón (sin rosa)
TINTA = HexColor("#2e211a")
MARRON = HexColor("#6a2f12")
ACENTO = HexColor("#8a4a26")
LINEA = HexColor("#4a2c1a")
GRIS = HexColor("#7a6f63")
GRIS_CLARO = HexColor("#a39a8d")
TEXTO_SUAVE = HexColor("#4a3d33")
FONDO = HexColor("#fdfbf8")
CREMA = HexColor("#f3e9dc")
NOTA = HexColor("#3a2416")

_FUENTES = {
    "Titulo": "PlayfairDisplay-SemiBold.ttf",
    "Texto": "Raleway-Regular.ttf",
    "Medio": "Raleway-SemiBold.ttf",
    "Negrita": "Raleway-Bold.ttf",
}


def _registrar_fuentes() -> None:
    for nombre, archivo in _FUENTES.items():
        if nombre not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(nombre, str(RECURSOS / archivo)))


def _dinero(valor, moneda: str) -> str:
    return f"{moneda} {numero(valor)}"


def _cantidad(valor) -> str:
    texto = numero(valor)
    return texto[:-3] if texto.endswith(",00") else texto


def _redondear(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class _Lienzo:
    """Canvas de reportlab con coordenadas desde arriba (como en la plantilla HTML)."""

    def __init__(self, salida: BytesIO, titulo: str):
        self.c = Canvas(salida, pagesize=A4, pageCompression=1)
        self.c.setTitle(titulo)
        self.c.setAuthor("DecoJerry")
        self.c.setCreator("Panel DecoJerry")

    def texto(self, x, y, texto, fuente="Texto", tam=9.5, color=TINTA, alinear="izq", espaciado=0):
        self.c.setFont(fuente, tam)
        self.c.setFillColor(color)
        if espaciado:
            ancho = pdfmetrics.stringWidth(texto, fuente, tam) + espaciado * max(len(texto) - 1, 0)
            if alinear == "der":
                x -= ancho
            t = self.c.beginText(x, ALTO - y)
            t.setFont(fuente, tam)
            t.setCharSpace(espaciado)
            t.textOut(texto)
            t.setCharSpace(0)  # el espaciado es estado del PDF: si no se repone, afecta a todo lo demás
            self.c.drawText(t)
            return
        if alinear == "der":
            self.c.drawRightString(x, ALTO - y, texto)
        else:
            self.c.drawString(x, ALTO - y, texto)

    def etiqueta(self, x, y, texto, alinear="izq", color=ACENTO):
        """Rótulo pequeño en mayúsculas con letras separadas (.k de la plantilla)."""
        self.texto(x, y, texto.upper(), "Negrita", 6.8, color, alinear, espaciado=0.95)

    def parrafo(self, x, y, texto, ancho, fuente="Texto", tam=9, color=TEXTO_SUAVE, interlineado=1.45,
                max_lineas=None) -> float:
        """Escribe `texto` partido en líneas; devuelve la y de la línea siguiente."""
        lineas = []
        for bloque in (texto or "").splitlines() or [""]:
            lineas += simpleSplit(bloque, fuente, tam, ancho) or [""]
        if max_lineas and len(lineas) > max_lineas:
            lineas = lineas[:max_lineas]
            lineas[-1] = lineas[-1].rstrip(" .,;") + "…"
        for linea in lineas:
            self.texto(x, y, linea, fuente, tam, color)
            y += tam * interlineado
        return y

    def linea(self, x1, y1, x2, y2, color=LINEA, grosor=0.6):
        self.c.setStrokeColor(color)
        self.c.setLineWidth(grosor)
        self.c.line(x1, ALTO - y1, x2, ALTO - y2)

    def rect(self, x, y, w, h, relleno, radio=0, alfa=1.0):
        self.c.saveState()
        self.c.setFillColor(Color(relleno.red, relleno.green, relleno.blue, alpha=alfa))
        if radio:
            self.c.roundRect(x, ALTO - y - h, w, h, radio, stroke=0, fill=1)
        else:
            self.c.rect(x, ALTO - y - h, w, h, stroke=0, fill=1)
        self.c.restoreState()


def _cabecera(l: _Lienzo, titulo: str, subtitulo: str, derecha: tuple[str, str]) -> None:
    alto = 46 * mm
    l.rect(0, 0, ANCHO, ALTO, FONDO)
    l.c.drawImage(ImageReader(str(RECURSOS / "listones.jpg")), 0, ALTO - alto, ANCHO, alto,
                  preserveAspectRatio=False)
    # Velo marrón oscuro en degradado, como el linear-gradient de la plantilla.
    pasos = 40
    for i in range(pasos):
        t = i / (pasos - 1)
        r, g, b = (40 + 32 * t) / 255, (26 + 14 * t) / 255, (18 + 2 * t) / 255
        l.c.setFillColor(Color(r, g, b, alpha=0.95 - 0.15 * t))
        l.c.rect(ANCHO * i / pasos, ALTO - alto, ANCHO / pasos + 0.5, alto, stroke=0, fill=1)

    # Logo redondo con borde crema
    d = 22 * mm
    x, y = MARGEN, 9 * mm + 1 * mm
    l.c.saveState()
    camino = l.c.beginPath()
    camino.circle(x + d / 2, ALTO - y - d / 2, d / 2)
    l.c.clipPath(camino, stroke=0)
    l.c.drawImage(ImageReader(str(RECURSOS / "logo.png")), x, ALTO - y - d, d, d)
    l.c.restoreState()
    l.c.setStrokeColor(CREMA)
    l.c.setLineWidth(1.1)
    l.c.circle(x + d / 2, ALTO - y - d / 2, d / 2)

    tx = x + d + 6 * mm
    l.texto(tx, 22 * mm, titulo, "Titulo", 24, HexColor("#ffffff"))
    l.texto(tx, 28.5 * mm, subtitulo, "Texto", 9, CREMA)
    rotulo, valor = derecha
    l.texto(ANCHO - MARGEN, 19 * mm, rotulo, "Texto", 8, HexColor("#f8efe2"), "der")
    l.texto(ANCHO - MARGEN, 24.5 * mm, valor, "Negrita", 11, HexColor("#ffffff"), "der", espaciado=0.2)


def _pie(l: _Lienzo, negocio: dict, pagina: int, total_paginas: int) -> None:
    y = ALTO - 9 * mm
    izq = f"DecoJerry · Carpintería a medida · {negocio.get('direccion', '')}".rstrip(" ·")
    der = f"WhatsApp {negocio.get('telefono', '')}".strip()
    if total_paginas > 1:
        der += f"   ·   Página {pagina} de {total_paginas}"
    l.texto(MARGEN, y, izq, "Texto", 7, GRIS_CLARO)
    l.texto(ANCHO - MARGEN, y, der, "Texto", 7, GRIS_CLARO, "der")


def _tarjeta(l: _Lienzo, cifras: list[tuple[str, str, str]]) -> float:
    """Tarjeta blanca que monta sobre la cabecera con las tres cifras clave."""
    x, y, w, h = MARGEN, 38 * mm, ANCHO - 2 * MARGEN, 24 * mm
    # sombra suave
    for i, alfa in enumerate((0.05, 0.04, 0.03)):
        l.rect(x - i * 0.6, y + 1.2 * mm + i * 0.6, w + i * 1.2, h, TINTA, 2 * mm, alfa)
    l.rect(x, y, w, h, FONDO, 2 * mm)
    proporciones = (1.25, 1.0, 1.15)
    suma = sum(proporciones)
    cx = x
    for i, ((rotulo, cifra, nota), p) in enumerate(zip(cifras, proporciones)):
        ancho = w * p / suma
        if i:
            l.linea(cx, y + 4 * mm, cx, y + h - 4 * mm)
        px = cx + 5 * mm
        l.etiqueta(px, y + 7.5 * mm, rotulo)
        tam = 18
        while pdfmetrics.stringWidth(cifra, "Titulo", tam) > ancho - 9 * mm and tam > 11:
            tam -= 0.5
        l.texto(px, y + 15 * mm, cifra, "Titulo", tam, MARRON)
        l.texto(px, y + 19.5 * mm, nota, "Texto", 7.6, GRIS)
        cx += ancho
    return y + h


COLUMNAS = [  # (título, ancho relativo, alineación)
    ("#", 0.05, "izq"), ("Concepto", 0.47, "izq"), ("Cantidad", 0.13, "der"),
    ("Precio unit.", 0.17, "der"), ("Importe", 0.18, "der"),
]


def _encabezado_tabla(l: _Lienzo, y: float, columnas) -> float:
    ancho = ANCHO - 2 * MARGEN
    x = MARGEN
    for titulo, rel, alin in columnas:
        w = ancho * rel
        l.etiqueta(x + w if alin == "der" else x, y, titulo, alin)
        x += w
    y += 3 * mm
    l.linea(MARGEN, y, ANCHO - MARGEN, y, TINTA, 1.1)
    return y


def _filas(lineas, con_iva: bool):
    for i, linea in enumerate(lineas, 1):
        base = _redondear(linea.cantidad * linea.precio_unitario)
        iva = Decimal(linea.impuesto_pct or 0)
        desc = linea.descripcion or ""
        if con_iva and iva:
            desc += f"  (IVA {_cantidad(iva)} %)"
        yield (str(i), desc, _cantidad(linea.cantidad), numero(linea.precio_unitario), numero(base))


def generar_pdf(presupuesto, cliente, lineas) -> bytes:
    """Devuelve el PDF (bytes) del presupuesto con sus líneas, listo para descargar o enviar."""
    _registrar_fuentes()
    negocio = cargar_catalogo().get("negocio", {})
    moneda = negocio.get("moneda", "USD")
    anticipo_pct = Decimal(str(config.PRESUPUESTO_ANTICIPO_PCT))

    subtotal = sum((_redondear(li.cantidad * li.precio_unitario) for li in lineas), Decimal(0))
    impuestos = sum((_redondear(li.cantidad * li.precio_unitario * (li.impuesto_pct or 0) / 100)
                     for li in lineas), Decimal(0))
    total = Decimal(presupuesto.total if presupuesto.total is not None else subtotal + impuestos)
    anticipo = _redondear(total * anticipo_pct / 100)
    resto = total - anticipo
    con_iva = impuestos > 0
    valido_hasta = presupuesto.valido_hasta or (presupuesto.fecha + timedelta(days=15)
                                                if presupuesto.fecha else None)

    salida = BytesIO()
    l = _Lienzo(salida, f"Cotización {presupuesto.numero} · DecoJerry")
    filas = list(_filas(lineas, con_iva))
    ancho_tabla = ANCHO - 2 * MARGEN
    ancho_concepto = ancho_tabla * COLUMNAS[1][1] - 4 * mm

    # Reparto previo de filas por página para poder numerar «Página X de N».
    # Mismas medidas que al dibujar cada fila (6,2 mm + 3,6 mm + 12 pt por línea extra del concepto).
    def alto_fila(f):
        return 9.8 * mm + (max(1, len(simpleSplit(f[1], "Texto", 9.4, ancho_concepto))) - 1) * 12

    limite_primera = ALTO - 92 * mm      # reservado: totales, condiciones, firmas y pie
    limite_resto = ALTO - 24 * mm
    paginas, actual, y = [], [], 106 * mm  # y aproximada del encabezado de la tabla en la página 1
    for f in filas:
        h = alto_fila(f)
        if actual and y + h > (limite_primera if not paginas else limite_resto):
            paginas.append(actual)
            actual, y = [], 63 * mm
        actual.append(f)
        y += h
    paginas.append(actual)
    # Si la última página no deja sitio a totales y condiciones, se añade una más.
    necesita_extra = len(paginas) > 1 and y > ALTO - 92 * mm
    total_paginas = len(paginas) + (1 if necesita_extra else 0)

    titulo_proyecto = (lineas[0].descripcion if lineas else "") or "Mueble a medida"

    for n, bloque in enumerate(paginas, 1):
        if n == 1:
            _cabecera(l, "Cotización", "DecoJerry · Carpintería a medida",
                      ("Nº", presupuesto.numero))
            l.texto(ANCHO - MARGEN, 29.5 * mm, fecha(presupuesto.fecha), "Texto", 8, HexColor("#f8efe2"), "der")
            fin_tarjeta = _tarjeta(l, [
                ("Total", _dinero(total, moneda),
                 f"Válido hasta el {fecha(valido_hasta)}" if valido_hasta else f"Precio en {moneda}"),
                (f"Anticipo {_cantidad(anticipo_pct)} %", _dinero(anticipo, moneda), "Para iniciar el trabajo"),
                ("Resto", _dinero(resto, moneda), "Contra entrega"),
            ])
            # Cliente y proyecto
            y = fin_tarjeta + 9 * mm
            col2 = MARGEN + 53 * mm
            l.etiqueta(MARGEN, y, "Cliente")
            l.etiqueta(col2, y, "Proyecto")
            yc = y + 5 * mm
            l.texto(MARGEN, yc, (cliente.nombre if cliente else "") or "—", "Negrita", 9, TINTA)
            yc += 4.6 * mm
            for dato in (cliente.telefono, cliente.ciudad) if cliente else ():
                if dato:
                    l.texto(MARGEN, yc, dato, "Texto", 9, TEXTO_SUAVE)
                    yc += 4.6 * mm
            yp = l.parrafo(col2, y + 7 * mm, titulo_proyecto, ANCHO - MARGEN - col2, "Titulo", 15, MARRON,
                           1.15, max_lineas=2)
            if len(lineas) > 1:
                l.texto(col2, yp + 0.5 * mm, f"{len(lineas)} conceptos · detalle abajo", "Texto", 8.5, GRIS)
            y = max(yc, yp + 4 * mm) + 8 * mm
        else:
            _cabecera(l, "Cotización", f"Continuación · {presupuesto.numero}", ("Fecha", fecha(presupuesto.fecha)))
            y = 60 * mm

        y = _encabezado_tabla(l, y, COLUMNAS)
        for fila in bloque:
            lineas_concepto = simpleSplit(fila[1], "Texto", 9.4, ancho_concepto) or [""]
            y += 6.2 * mm
            x = MARGEN
            for (titulo, rel, alin), valor in zip(COLUMNAS, fila):
                w = ancho_tabla * rel
                if titulo == "Concepto":
                    yy = y
                    for t in lineas_concepto:
                        l.texto(x, yy, t, "Texto", 9.4, TINTA)
                        yy += 12
                elif titulo == "#":
                    l.texto(x + 1, y, valor, "Texto", 8.5, GRIS_CLARO)
                else:
                    fuente = "Medio" if titulo == "Importe" else "Texto"
                    l.texto(x + w, y, valor, fuente, 9, TINTA if titulo == "Importe" else TEXTO_SUAVE, "der")
                x += w
            y += (len(lineas_concepto) - 1) * 12 + 3.6 * mm
            l.linea(MARGEN, y, ANCHO - MARGEN, y, HexColor("#cfc4b6"), 0.5)

        if not bloque:
            y += 7 * mm
            l.texto(MARGEN + ancho_tabla * 0.05, y, "Sin conceptos todavía: añade líneas al presupuesto.",
                    "Texto", 9, GRIS)
            y += 4 * mm

        if n < len(paginas):
            l.texto(ANCHO - MARGEN, y + 6 * mm, "Continúa en la página siguiente →", "Texto", 8, GRIS, "der")
            _pie(l, negocio, n, total_paginas)
            l.c.showPage()

    if necesita_extra:
        _pie(l, negocio, len(paginas), total_paginas)
        l.c.showPage()
        _cabecera(l, "Cotización", f"Continuación · {presupuesto.numero}", ("Fecha", fecha(presupuesto.fecha)))
        y = 60 * mm

    # Totales
    y += 7 * mm
    xr = ANCHO - MARGEN
    xl = xr - 70 * mm
    if con_iva:
        for rotulo, valor in (("Subtotal", subtotal), ("Impuestos", impuestos)):
            l.texto(xl, y, rotulo, "Texto", 9, TEXTO_SUAVE)
            l.texto(xr, y, _dinero(valor, moneda), "Texto", 9, TEXTO_SUAVE, "der")
            y += 5.2 * mm
    l.texto(xl, y + 1, "Total", "Titulo", 12, MARRON)
    l.texto(xr, y + 1, _dinero(total, moneda), "Titulo", 12, MARRON, "der")
    y += 3.5 * mm
    l.linea(xl, y, xr, y, LINEA, 1.1)

    # Condiciones (fijas al pie de la última página)
    y = ALTO - 62 * mm
    l.linea(MARGEN, y, ANCHO - MARGEN, y, LINEA, 0.8)
    condiciones = [
        ("Validez", f"Hasta el {fecha(valido_hasta)}." if valido_hasta else "15 días desde la fecha de emisión."),
        ("Anticipo", f"{_cantidad(anticipo_pct)} % al aprobar; el resto contra entrega."),
        ("Pago", f"Precios en {moneda}. Consulte el pago en bolívares al cambio del día."),
        ("Garantía", "12 meses contra defectos de fabricación."),
    ]
    ancho_col = (ANCHO - 2 * MARGEN - 3 * 5 * mm) / 4
    for i, (rotulo, texto) in enumerate(condiciones):
        x = MARGEN + i * (ancho_col + 5 * mm)
        l.texto(x, y + 5 * mm, rotulo, "Negrita", 8, MARRON)
        l.parrafo(x, y + 9 * mm, texto, ancho_col, "Texto", 8, TEXTO_SUAVE, 1.4)

    # Firmas
    y = ALTO - 26 * mm
    mitad = (ANCHO - 2 * MARGEN - 10 * mm) / 2
    for i, (titulo, sub) in enumerate((("Cliente", "Firma y fecha de aprobación"),
                                       ("DecoJerry", f"WhatsApp {negocio.get('telefono', '')}".strip()))):
        x = MARGEN + i * (mitad + 10 * mm)
        l.linea(x, y, x + mitad, y, LINEA, 0.6)
        l.texto(x, y + 4 * mm, titulo, "Negrita", 8.2, TINTA)
        l.texto(x, y + 7.6 * mm, sub, "Texto", 7.6, GRIS)
    _pie(l, negocio, total_paginas, total_paginas)
    l.c.showPage()
    l.c.save()
    return salida.getvalue()
