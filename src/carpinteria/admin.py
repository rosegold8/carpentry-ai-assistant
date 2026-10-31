"""Panel /admin: resumen del negocio con clientes (SQLite) e inventario (catálogo JSON).

Es una demo sin autenticación; en un proyecto real habría que protegerlo
(por ejemplo con OAuth2 o, como mínimo, HTTP Basic detrás de HTTPS).
"""

from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from .catalogo import cargar_catalogo
from .clientes import listar_clientes

router = APIRouter(prefix="/admin", tags=["admin"])

RUTA_PLANTILLA = Path(__file__).resolve().parent / "templates" / "admin.html"
# Por debajo de estos m² se avisa de que hay que reponer el material.
STOCK_BAJO_M2 = 15
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# --- Cálculos (sin HTML, se pueden probar por separado y exponer como JSON) ---

def _meses_entre(inicio: date, fin: date) -> list[str]:
    """Lista de meses 'AAAA-MM' desde `inicio` hasta `fin`, ambos incluidos."""
    meses, anio, mes = [], inicio.year, inicio.month
    while (anio, mes) <= (fin.year, fin.month):
        meses.append(f"{anio:04d}-{mes:02d}")
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return meses


def resumen_negocio(clientes: list[dict], catalogo: dict) -> dict:
    """Indicadores del panel calculados a partir de los clientes y del catálogo."""
    total = len(clientes)
    activos = sum(c["activo"] for c in clientes)

    altas = Counter(c["fecha_registro"][:7] for c in clientes)
    fechas = [date.fromisoformat(c["fecha_registro"]) for c in clientes]
    meses = _meses_entre(min(fechas), max(fechas)) if fechas else []
    ultimo_anio = max(fechas).year if fechas else None

    materiales = [
        {
            "nombre": nombre,
            "precio_m2": datos["precio_m2"],
            "stock_m2": datos["stock_m2"],
            "valor": datos["precio_m2"] * datos["stock_m2"],
            "stock_bajo": datos["stock_m2"] < STOCK_BAJO_M2,
        }
        for nombre, datos in catalogo["materiales"].items()
    ]

    return {
        "clientes": {
            "total": total,
            "activos": activos,
            "porcentaje_activos": round(100 * activos / total) if total else 0,
            "ciudades": len({c["ciudad"] for c in clientes}),
            "altas_ultimo_anio": sum(f.year == ultimo_anio for f in fechas),
            "ultimo_anio": ultimo_anio,
            "altas_por_mes": [{"mes": m, "altas": altas.get(m, 0)} for m in meses],
        },
        "inventario": {
            "valor_total": sum(m["valor"] for m in materiales),
            "moneda": catalogo["negocio"].get("moneda", "USD"),
            "alertas": [m["nombre"] for m in materiales if m["stock_bajo"]],
            "materiales": materiales,
        },
    }


# --- Piezas de HTML ---

def _iniciales(c: dict) -> str:
    return (c["nombre"][:1] + c["apellidos"][:1]).upper()


def _fila_cliente(c: dict) -> str:
    estado = (
        '<span class="pill pill-ok">Activo</span>' if c["activo"]
        else '<span class="pill pill-off">Inactivo</span>'
    )
    nombre = f'{c["nombre"]} {c["apellidos"]}'
    busqueda = f'{nombre} {c["email"]} {c["ciudad"]}'.lower()
    return (
        f'<tr data-buscar="{escape(busqueda)}" data-activo="{int(c["activo"])}">'
        f'<td class="num">{c["id"]}</td>'
        f'<td><div class="persona"><span class="avatar" style="--h:{(c["id"] * 23) % 45 + 8};--l:{34 + (c["id"] * 7) % 18}%">'
        f'{escape(_iniciales(c))}</span><div><b>{escape(nombre)}</b>'
        f'<small>{escape(c["email"])}</small></div></div></td>'
        f'<td>{escape(c["telefono"])}</td>'
        f'<td>{escape(c["ciudad"])}</td>'
        f'<td class="num">{escape(c["fecha_registro"])}</td>'
        f"<td>{estado}</td></tr>"
    )


def _grafico_altas(altas_por_mes: list[dict]) -> str:
    """Gráfico de barras en SVG (sin librerías) con las altas de clientes por mes."""
    if not altas_por_mes:
        return '<p class="vacio">Todavía no hay clientes.</p>'
    ancho, alto, margen = 640, 200, 24
    maximo = max(m["altas"] for m in altas_por_mes) or 1
    paso = ancho / len(altas_por_mes)
    barra = paso * 0.62
    partes = []
    for i, m in enumerate(altas_por_mes):
        h = (alto - margen * 2) * m["altas"] / maximo
        x = i * paso + (paso - barra) / 2
        y = alto - margen - h
        anio, mes = m["mes"].split("-")
        etiqueta = MESES[int(mes) - 1] + (f" {anio[2:]}" if mes == "01" or i == 0 else "")
        partes.append(
            f'<g><title>{escape(etiqueta)}: {m["altas"]} alta(s)</title>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{barra:.1f}" height="{max(h, 2):.1f}" rx="4" '
            f'class="{"barra" if m["altas"] else "barra vacia"}"/>'
            + (f'<text x="{x + barra / 2:.1f}" y="{y - 6:.1f}" class="valor">{m["altas"]}</text>' if m["altas"] else "")
            + f'<text x="{x + barra / 2:.1f}" y="{alto - 6}" class="eje">{escape(etiqueta)}</text></g>'
        )
    return (
        f'<svg viewBox="0 0 {ancho} {alto}" class="grafico" role="img" '
        f'aria-label="Altas de clientes por mes">'
        f'<line x1="0" x2="{ancho}" y1="{alto - margen}" y2="{alto - margen}" class="base"/>'
        + "".join(partes) + "</svg>"
    )


def _barras_stock(materiales: list[dict]) -> str:
    maximo = max((m["stock_m2"] for m in materiales), default=1) or 1
    filas = []
    for m in sorted(materiales, key=lambda m: m["stock_m2"], reverse=True):
        aviso = '<span class="pill pill-off">Reponer</span>' if m["stock_bajo"] else ""
        filas.append(
            f'<li class="{"bajo" if m["stock_bajo"] else ""}">'
            f'<div class="stock-cab"><b>{escape(m["nombre"].upper() if m["nombre"] == "mdf" else m["nombre"].capitalize())}</b>'
            f'{aviso}<span class="num">{m["stock_m2"]} m² · {m["precio_m2"]} $/m²</span></div>'
            f'<div class="pista"><div class="relleno" style="width:{100 * m["stock_m2"] / maximo:.1f}%"></div></div></li>'
        )
    return "".join(filas)


def _tarjetas_productos(productos: dict) -> str:
    return "".join(
        f'<article class="tarjeta producto"><h4>{escape(nombre.capitalize())}</h4>'
        f'<p>{escape(p["descripcion"])}</p>'
        f'<dl><div><dt>Mano de obra</dt><dd>{p["mano_de_obra"]} $</dd></div>'
        f'<div><dt>Entrega</dt><dd>{p["dias_entrega"]} días</dd></div></dl></article>'
        for nombre, p in productos.items()
    )


def _miles(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


# --- Endpoints ---

@router.get("", response_class=HTMLResponse)
def panel_admin() -> str:
    """Página HTML del panel: indicadores, gráficos, inventario y clientes."""
    clientes = listar_clientes()
    catalogo = cargar_catalogo()
    datos = resumen_negocio(clientes, catalogo)
    cli, inv = datos["clientes"], datos["inventario"]
    alertas = ", ".join(a.upper() if a == "mdf" else a.capitalize() for a in inv["alertas"])

    plantilla = Template(RUTA_PLANTILLA.read_text(encoding="utf-8"))
    return plantilla.substitute(
        negocio=escape(catalogo["negocio"]["nombre"]),
        hoy=date.today().strftime("%d/%m/%Y"),
        total=cli["total"],
        activos=cli["activos"],
        pct_activos=cli["porcentaje_activos"],
        ciudades=cli["ciudades"],
        altas_anio=cli["altas_ultimo_anio"],
        ultimo_anio=cli["ultimo_anio"] or "",
        valor_inventario=_miles(inv["valor_total"]),
        moneda=escape(inv["moneda"]),
        n_alertas=len(inv["alertas"]),
        texto_alertas=escape(alertas) if alertas else "Todo el stock está en niveles normales",
        grafico_altas=_grafico_altas(cli["altas_por_mes"]),
        barras_stock=_barras_stock(inv["materiales"]),
        productos=_tarjetas_productos(catalogo["productos"]),
        filas="".join(_fila_cliente(c) for c in clientes),
    )


@router.get("/clientes")
def clientes_json() -> list[dict]:
    """Los clientes en formato JSON."""
    return listar_clientes()


@router.get("/resumen")
def resumen_json() -> dict:
    """Los indicadores del panel en formato JSON."""
    return resumen_negocio(listar_clientes(), cargar_catalogo())
