"""Conexión de SOLO LECTURA a la BD del cotizador (`cotizador_carpinteria`).

Es un segundo motor, independiente del de `Database_Carpentry` (panel /admin).
Se crea al primer uso: si no está configurado, el chatbot sigue con el catálogo.
"""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url

from .. import config


def configurado() -> bool:
    return bool(config.COTIZADOR_DB_URL or config.COTIZADOR_DB_PASSWORD)


def url_cotizador() -> URL:
    if config.COTIZADOR_DB_URL:
        return make_url(config.COTIZADOR_DB_URL)
    return URL.create(
        "mysql+pymysql",
        username=config.COTIZADOR_DB_USER,
        password=config.COTIZADOR_DB_PASSWORD,
        host=config.COTIZADOR_DB_HOST,
        port=config.COTIZADOR_DB_PORT,
        database=config.COTIZADOR_DB_NAME,
        query={"charset": "utf8mb4"},
    )


@lru_cache
def motor() -> Engine:
    url = url_cotizador()
    if url.get_backend_name() == "sqlite":
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_size=3, max_overflow=2, pool_pre_ping=True, pool_recycle=1800)
