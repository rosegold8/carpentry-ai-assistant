"""Exportación de la base de datos a Excel (.xlsx) y CSV.

Dos usos:
- Libro completo: una hoja por tabla del negocio, para respaldo o para revisar en Excel.
- Una lista del panel con la búsqueda y los filtros que tenga puestos.

Excel es de solo lectura: los cambios se hacen en el panel. Las claves foráneas salen
con su nombre legible (cliente, proveedor...) y también con su ID, para poder cruzar hojas.
"""

import csv
import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import repositorio as repo
from .recursos import RECURSOS, Recurso

MAX_FILAS = 100_000          # tope por hoja: protege la memoria del servidor
_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")  # inyección de fórmulas al abrir el archivo
_CABECERA = PatternFill("solid", fgColor="E8DCC8")
_FORMATO_NUMERO = "#,##0.00"
_FORMATO_FECHA = "DD/MM/YYYY"


def columnas(rec: Recurso) -> list[tuple[str, str]]:
    """(clave, título) de cada columna exportada. Los `ref` llevan nombre e ID."""
    cols = [("id", "ID")]
    for c in rec.campos:
        if c.tipo == "ref":
            cols.append((c.nombre, c.etiqueta))
            cols.append((c.nombre + "#", f"{c.etiqueta} (ID)"))
        else:
            cols.append((c.nombre, c.etiqueta))
    return cols


def _valor(rec: Recurso, fila, clave: str, refs: dict):
    if clave == "id":
        return fila.id
    if clave.endswith("#"):
        return getattr(fila, clave[:-1])
    campo = rec.campos_por_nombre[clave]
    valor = getattr(fila, clave)
    if valor is None:
        return None
    if campo.tipo == "ref":
        return refs.get(clave, {}).get(valor, f"#{valor}")
    if campo.tipo == "booleano":
        return "Sí" if valor else "No"
    return valor


def _texto_seguro(valor):
    """Un texto que empieza por = + - @ se marcaría como fórmula: se antepone un apóstrofo."""
    if isinstance(valor, str) and valor.startswith(_PELIGROSOS):
        return "'" + valor
    return valor


def filas_de(db, rec: Recurso, q: str = "", filtros: dict | None = None, orden: str = ""):
    """Todas las filas (sin paginar) con la misma búsqueda/filtros/orden que el listado."""
    filas, _ = repo.listar(db, rec, q, filtros, orden, pagina=1, por_pagina=MAX_FILAS)
    return filas, repo.etiquetas_ref(db, rec, filas)


def _hoja(ws, rec: Recurso, filas, refs) -> None:
    cols = columnas(rec)
    ws.append([titulo for _, titulo in cols])
    for celda in ws[1]:
        celda.font = Font(bold=True)
        celda.fill = _CABECERA
        celda.alignment = Alignment(vertical="center")
    for fila in filas:
        ws.append([_texto_seguro(_valor(rec, fila, clave, refs)) for clave, _ in cols])
    # Formatos y anchos.
    for i, (clave, titulo) in enumerate(cols, start=1):
        letra = get_column_letter(i)
        campo = rec.campos_por_nombre.get(clave)
        if campo and campo.tipo == "decimal":
            for (celda,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                celda.number_format = _FORMATO_NUMERO
        elif campo and campo.tipo == "fecha":
            for (celda,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                celda.number_format = _FORMATO_FECHA
        ancho = max([len(titulo)] + [len(str(c.value)) for (c,) in
                                      ws.iter_rows(min_row=2, max_row=min(ws.max_row, 200),
                                                   min_col=i, max_col=i) if c.value is not None])
        ws.column_dimensions[letra].width = min(max(ancho + 2, 8), 50)
    ws.freeze_panes = "B2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def _a_bytes(wb: Workbook) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _nombre_hoja(rec: Recurso) -> str:
    # Excel: máx. 31 caracteres y sin : \ / ? * [ ]
    return rec.titulo[:31]


def libro_completo(db) -> bytes:
    """Un .xlsx con una hoja por tabla y una hoja «Léeme» al principio."""
    wb = Workbook()
    leeme = wb.active
    leeme.title = "Léeme"
    leeme.append(["Copia de la base de datos de DecoJerry"])
    leeme["A1"].font = Font(bold=True, size=14)
    leeme.append([f"Generada el {datetime.now().strftime('%d/%m/%Y %H:%M')}"])
    leeme.append([])
    leeme.append(["Este archivo es solo para consultar o guardar como respaldo."])
    leeme.append(["Los cambios que hagas aquí NO vuelven a la base: edita en el panel /admin."])
    leeme.append(["Las columnas «(ID)» sirven para cruzar hojas (p. ej. el cliente de un presupuesto)."])
    leeme.append([])
    leeme.append(["Hoja", "Registros"])
    for celda in leeme[8]:
        celda.font = Font(bold=True)
    leeme.column_dimensions["A"].width = 80
    for rec in RECURSOS.values():
        filas, refs = filas_de(db, rec)
        _hoja(wb.create_sheet(_nombre_hoja(rec)), rec, filas, refs)
        leeme.append([rec.titulo, len(filas)])
    return _a_bytes(wb)


def lista_xlsx(db, rec: Recurso, q: str = "", filtros: dict | None = None, orden: str = "") -> bytes:
    wb = Workbook()
    filas, refs = filas_de(db, rec, q, filtros, orden)
    ws = wb.active
    ws.title = _nombre_hoja(rec)
    _hoja(ws, rec, filas, refs)
    return _a_bytes(wb)


def _csv_valor(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, Decimal):
        return f"{valor:.2f}".replace(".", ",")
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%d/%m/%Y")
    return str(_texto_seguro(valor))


def lista_csv(db, rec: Recurso, q: str = "", filtros: dict | None = None, orden: str = "") -> bytes:
    """CSV con «;» y BOM UTF-8: así Excel en español lo abre con tildes y columnas bien."""
    filas, refs = filas_de(db, rec, q, filtros, orden)
    cols = columnas(rec)
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow([titulo for _, titulo in cols])
    for fila in filas:
        escritor.writerow([_csv_valor(_valor(rec, fila, clave, refs)) for clave, _ in cols])
    return ("﻿" + salida.getvalue()).encode("utf-8")
