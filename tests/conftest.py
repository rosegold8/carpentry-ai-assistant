"""Utilidades compartidas por las pruebas: un cliente falso compatible con OpenAI."""

import json
from types import SimpleNamespace

import pytest


def llamada_herramienta(nombre, argumentos, id_="call_1"):
    funcion = SimpleNamespace(name=nombre, arguments=json.dumps(argumentos))
    return SimpleNamespace(id=id_, type="function", function=funcion)


def respuesta(texto=None, *llamadas):
    mensaje = SimpleNamespace(content=texto, tool_calls=list(llamadas) or None)
    return SimpleNamespace(choices=[SimpleNamespace(message=mensaje)])


class ClienteFalso:
    """Imita `OpenAI().chat.completions.create` devolviendo respuestas preparadas en orden."""

    def __init__(self, respuestas):
        self._respuestas = list(respuestas)
        self.llamadas = []
        # para poder usar cliente.chat.completions.create(...)
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.llamadas.append(kwargs)
        return self._respuestas.pop(0)


@pytest.fixture
def cliente_falso():
    return ClienteFalso


# --- Panel /admin: base de datos de prueba, usuarios y Drive simulado ---

import os
import re

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from carpinteria import config
from carpinteria.admin import drive
from carpinteria.admin.modelos import Base, Usuario
from carpinteria.admin.seguridad import hash_password
from carpinteria.api import app
from carpinteria.db import get_db

# SQLite en memoria por defecto; en CI se prueba contra MariaDB con TEST_DB_URL.
TEST_DB_URL = os.getenv("TEST_DB_URL", "sqlite://")
PASSWORD = "clave-de-prueba-123"


def _motor_pruebas():
    if TEST_DB_URL.startswith("sqlite"):
        motor = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(motor, "connect")
        def _claves_foraneas(conexion, _):
            conexion.execute("PRAGMA foreign_keys=ON")

        return motor
    # READ COMMITTED: la sesión de la prueba ve al instante lo que guarda la app en su propia conexión
    # (con REPEATABLE READ, el valor por defecto de InnoDB, vería una foto fija de la base).
    return create_engine(TEST_DB_URL, pool_pre_ping=True, isolation_level="READ COMMITTED")


_MOTOR = _motor_pruebas()
_SESIONES = sessionmaker(bind=_MOTOR, expire_on_commit=False)


@pytest.fixture
def db(monkeypatch):
    """Base vacía para cada prueba y la app apuntando a ella."""
    monkeypatch.setattr(config, "COOKIE_SECURE", False)
    monkeypatch.setattr(config, "ADMIN_HOST", "")
    Base.metadata.drop_all(_MOTOR)
    Base.metadata.create_all(_MOTOR)

    def _get_db():
        with _SESIONES() as sesion:
            yield sesion

    app.dependency_overrides[get_db] = _get_db
    with _SESIONES() as sesion:
        yield sesion
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def crear_usuario(db):
    def _crear(email="admin@example.com", rol="admin", nombre="Admin", activo=True):
        usuario = Usuario(email=email, nombre=nombre, rol=rol, activo=activo,
                          password_hash=hash_password(PASSWORD))
        db.add(usuario)
        db.commit()
        return usuario
    return _crear


def csrf_de(html: str) -> str:
    return re.search(r'name="csrf_token" value="([0-9a-f]{64})"', html).group(1)


class Navegador:
    """TestClient con sesión iniciada y el token CSRF a mano."""

    def __init__(self, email):
        self.http = TestClient(app, base_url="http://testserver")
        r = self.http.post("/admin/login", data={"email": email, "password": PASSWORD},
                           follow_redirects=False)
        assert r.status_code == 303, r.text
        self.csrf = csrf_de(self.http.get("/admin").text)

    def get(self, url, **kw):
        return self.http.get(url, **kw)

    def post(self, url, data=None, **kw):
        datos = {"csrf_token": self.csrf, **(data or {})}
        return self.http.post(url, data=datos, follow_redirects=False, **kw)


@pytest.fixture
def entrar(crear_usuario):
    def _entrar(email="admin@example.com", rol="admin"):
        crear_usuario(email=email, rol=rol, nombre=rol.capitalize())
        return Navegador(email)
    return _entrar


class DriveFalso:
    """Imita las funciones de admin/drive.py sin tocar Google."""

    def __init__(self):
        self.archivos, self.carpetas, self.papelera = {}, {}, []

    def carpeta(self, nombre, padre=None):
        return self.carpetas.setdefault((nombre, padre), f"carpeta-{len(self.carpetas) + 1}")

    def subir(self, archivo, nombre, mime, carpeta_id):
        file_id = f"file-{len(self.archivos) + 1}"
        contenido = archivo.read()
        self.archivos[file_id] = {"name": nombre, "mimeType": mime, "contenido": contenido, "carpeta": carpeta_id}
        return {"id": file_id, "name": nombre, "mimeType": mime, "size": str(len(contenido)),
                "webViewLink": f"https://drive.google.com/file/d/{file_id}/view"}

    def descargar(self, file_id):
        a = self.archivos[file_id]
        return {"name": a["name"], "mimeType": a["mimeType"]}, a["contenido"]

    def a_papelera(self, file_id):
        self.papelera.append(file_id)


@pytest.fixture
def drive_falso(monkeypatch):
    falso = DriveFalso()
    for nombre in ("carpeta", "subir", "descargar", "a_papelera"):
        monkeypatch.setattr(drive, nombre, getattr(falso, nombre))
    return falso


# --- Base de conocimiento (RAG): carpeta temporal y embeddings sin red ---

@pytest.fixture(autouse=True)
def sin_modelo_real(monkeypatch):
    """Ninguna prueba carga (ni descarga) el modelo real de embeddings: si lo intenta, falla."""
    from carpinteria.rag import embedder as embeddings

    def prohibido(self, textos):
        raise AssertionError("Una prueba intentó usar el modelo real de embeddings; usa la fixture `conocimiento`.")

    monkeypatch.setattr(embeddings.FastEmbedEmbedder, "embed", prohibido)


@pytest.fixture
def conocimiento(db, tmp_path, monkeypatch):
    """RAG de pruebas: data/knowledge en una carpeta temporal y FakeEmbedder en vez del modelo real."""
    from carpinteria import db as modulo_db
    from carpinteria.rag import embedder as embeddings

    falso = embeddings.FakeEmbedder()
    carpeta = tmp_path / "knowledge"
    carpeta.mkdir()
    monkeypatch.setattr(config, "RAG_KNOWLEDGE_DIR", str(carpeta))
    monkeypatch.setattr(embeddings, "obtener_embedder", lambda: falso)
    # La tool del chat abre su propia sesión (no pasa por FastAPI): que use la BD de pruebas.
    monkeypatch.setattr(modulo_db, "nueva_sesion", lambda: _SESIONES())
    return SimpleNamespace(carpeta=carpeta, embedder=falso)
