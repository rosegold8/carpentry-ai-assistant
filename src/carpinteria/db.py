"""Conexión a MariaDB. Se crea al primer uso, así la web pública no depende de la BD."""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

from . import config


def url_bd() -> URL:
    """URL de conexión: DB_URL si existe; si no, MariaDB con las variables DB_*."""
    if config.DB_URL:
        return make_url(config.DB_URL)
    return URL.create(
        "mysql+pymysql",
        username=config.DB_USER,
        password=config.DB_PASSWORD,
        host=config.DB_HOST,
        port=config.DB_PORT,
        database=config.DB_NAME,
        query={"charset": "utf8mb4"},
    )


@lru_cache
def motor():
    url = url_bd()
    if url.get_backend_name() == "sqlite":
        return create_engine(url, connect_args={"check_same_thread": False})
    ssl = {"ssl": {"ca": config.DB_SSL_CA}} if config.DB_SSL_CA else {}
    return create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True,
                         pool_recycle=1800, connect_args=ssl)


@lru_cache
def _sesiones():
    return sessionmaker(bind=motor(), expire_on_commit=False)


def nueva_sesion():
    """Sesión de BD para scripts (fuera de una petición HTTP)."""
    return _sesiones()()


def get_db():
    """Dependencia de FastAPI: una sesión de BD por petición."""
    with _sesiones()() as sesion:
        yield sesion
