from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from carpinteria.admin.modelos import Sesion, Usuario
from carpinteria.api import app
from conftest import PASSWORD, Navegador


def test_sin_sesion_redirige_al_login(db):
    r = TestClient(app).get("/admin/clientes", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/login"


def test_web_publica_no_necesita_la_bd():
    # Sin fixture `db`: la parte pública responde aunque no haya MariaDB.
    assert TestClient(app).get("/salud").json() == {"estado": "ok"}


def test_login_correcto_crea_cookie_segura(db, crear_usuario):
    crear_usuario()
    r = TestClient(app).post("/admin/login", data={"email": "ADMIN@example.com ", "password": PASSWORD},
                             follow_redirects=False)
    assert r.status_code == 303
    cookie = r.headers["set-cookie"].lower()
    assert "admin_sid=" in cookie and "httponly" in cookie and "path=/admin" in cookie
    assert "samesite=strict" in cookie
    sesion = db.query(Sesion).one()
    assert len(sesion.token_hash) == 64 and sesion.token_hash not in r.headers["set-cookie"]


def test_mensaje_igual_si_el_email_no_existe(db, crear_usuario):
    crear_usuario()
    http = TestClient(app)
    mal_password = http.post("/admin/login", data={"email": "admin@example.com", "password": "otra-clave-larga"})
    no_existe = http.post("/admin/login", data={"email": "nadie@example.com", "password": "otra-clave-larga"})
    assert mal_password.status_code == no_existe.status_code == 400
    assert "Email o contraseña incorrectos" in mal_password.text
    assert "Email o contraseña incorrectos" in no_existe.text


def test_bloqueo_tras_5_fallos(db, crear_usuario):
    crear_usuario()
    http = TestClient(app)
    for _ in range(5):
        http.post("/admin/login", data={"email": "admin@example.com", "password": "mala-clave-123"})
    r = http.post("/admin/login", data={"email": "admin@example.com", "password": PASSWORD})
    assert r.status_code == 429  # ni siquiera la contraseña buena entra durante el bloqueo


def test_usuario_desactivado_no_entra(db, crear_usuario):
    crear_usuario(activo=False)
    r = TestClient(app).post("/admin/login", data={"email": "admin@example.com", "password": PASSWORD})
    assert r.status_code == 400


def test_sesion_caducada_redirige(db, entrar):
    nav = entrar()
    sesion = db.query(Sesion).one()
    sesion.expira_en = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    assert nav.get("/admin", follow_redirects=False).status_code == 303


def test_post_sin_csrf_devuelve_403(db, entrar):
    nav = entrar()
    r = nav.http.post("/admin/clientes/nuevo", data={"nombre": "X"}, follow_redirects=False)
    assert r.status_code == 403


def test_post_desde_otro_origen_devuelve_403(db, entrar):
    nav = entrar()
    r = nav.post("/admin/clientes/nuevo", {"nombre": "X"}, headers={"Origin": "https://malo.example"})
    assert r.status_code == 403


def test_logout_cierra_la_sesion(db, entrar):
    nav = entrar()
    assert nav.post("/admin/logout").status_code == 303
    assert db.query(Sesion).count() == 0
    assert nav.get("/admin", follow_redirects=False).status_code == 303


def test_cabeceras_de_seguridad(db, entrar):
    r = entrar().get("/admin")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "noindex" in r.headers["x-robots-tag"]
    assert "x-frame-options" not in TestClient(app).get("/salud").headers


def test_rutas_admin_fuera_de_docs():
    rutas = TestClient(app).get("/openapi.json").json()["paths"]
    assert not any(r.startswith("/admin") for r in rutas)


# --- Gestión de usuarios y roles ---

def test_editor_no_puede_crear_admins(db, entrar):
    nav = entrar("editor@example.com", "editor")
    r = nav.post("/admin/usuarios/nuevo", {"email": "nuevo@example.com", "nombre": "Nuevo", "rol": "admin",
                                           "activo": "1", "password": "x" * 12, "password2": "x" * 12})
    assert r.status_code == 400
    assert db.query(Usuario).filter_by(email="nuevo@example.com").first() is None


def test_editor_crea_editores(db, entrar):
    nav = entrar("editor@example.com", "editor")
    r = nav.post("/admin/usuarios/nuevo", {"email": "otro@example.com", "nombre": "Otro", "rol": "editor",
                                           "activo": "1", "password": "x" * 12, "password2": "x" * 12})
    assert r.status_code == 303
    assert db.query(Usuario).filter_by(email="otro@example.com").one().rol == "editor"


def test_editor_no_toca_a_un_admin(db, entrar, crear_usuario):
    admin = crear_usuario()
    nav = entrar("editor@example.com", "editor")
    assert nav.get(f"/admin/usuarios/{admin.id}/editar").status_code == 403
    r = nav.post(f"/admin/usuarios/{admin.id}/editar", {"email": admin.email, "nombre": "X", "rol": "editor"})
    assert r.status_code == 403


def test_editor_no_se_sube_a_admin(db, entrar):
    nav = entrar("editor@example.com", "editor")
    yo = db.query(Usuario).filter_by(email="editor@example.com").one()
    r = nav.post(f"/admin/usuarios/{yo.id}/editar",
                 {"email": yo.email, "nombre": "Editor", "rol": "admin", "activo": "1"})
    assert r.status_code == 400
    db.refresh(yo)
    assert yo.rol == "editor"


def test_editor_no_puede_borrar(db, entrar, crear_usuario):
    otro = crear_usuario("otro@example.com", rol="editor")
    nav = entrar("editor@example.com", "editor")
    assert nav.post(f"/admin/usuarios/{otro.id}/borrar").status_code == 403


def test_desactivar_cierra_sus_sesiones(db, entrar, crear_usuario):
    nav_admin = entrar()
    editor = crear_usuario("ed@example.com", rol="editor", nombre="Ed")
    nav_editor = Navegador("ed@example.com")
    r = nav_admin.post(f"/admin/usuarios/{editor.id}/editar",
                       {"email": editor.email, "nombre": "Ed", "rol": "editor"})  # sin "activo"
    assert r.status_code == 303
    assert nav_editor.get("/admin", follow_redirects=False).status_code == 303


def test_contrasena_corta_rechazada(db, entrar):
    nav = entrar()
    r = nav.post("/admin/usuarios/nuevo", {"email": "c@example.com", "nombre": "C", "rol": "editor",
                                           "activo": "1", "password": "corta", "password2": "corta"})
    assert r.status_code == 400 and "12 caracteres" in r.text
