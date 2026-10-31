"""Acceso a la base de datos SQLite de clientes (datos ficticios de ejemplo)."""

import os
import sqlite3
from pathlib import Path

# Rutas relativas a la raíz del repositorio, igual que en catalogo.py.
RAIZ = Path(__file__).resolve().parents[2]
RUTA_SCRIPT = RAIZ / "data" / "clientes.sql"
# Se puede cambiar en el .env, por ejemplo para apuntar a otra copia de la base.
RUTA_DB = Path(os.getenv("CLIENTES_DB", RAIZ / "data" / "clientes.db"))


def inicializar_db(ruta_db: Path = RUTA_DB, ruta_script: Path = RUTA_SCRIPT) -> None:
    """Crea la base y carga los datos de ejemplo si todavía no existe la tabla."""
    with sqlite3.connect(ruta_db) as conexion:
        existe = conexion.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'clientes'"
        ).fetchone()
        if not existe:
            conexion.executescript(ruta_script.read_text(encoding="utf-8"))


def listar_clientes(ruta_db: Path = RUTA_DB) -> list[dict]:
    """Devuelve todos los clientes ordenados por fecha de registro, del más reciente al más antiguo."""
    inicializar_db(ruta_db)
    with sqlite3.connect(ruta_db) as conexion:
        conexion.row_factory = sqlite3.Row
        filas = conexion.execute(
            "SELECT id, nombre, apellidos, email, telefono, ciudad, fecha_registro, activo "
            "FROM clientes ORDER BY fecha_registro DESC"
        ).fetchall()
    return [{**dict(fila), "activo": bool(fila["activo"])} for fila in filas]
