import io
from datetime import datetime, timezone

import pytest

from carpinteria.admin import drive
from carpinteria.admin import modelos as m
from carpinteria.admin.rutas.documentos import nombre_seguro

PDF = b"%PDF-1.7\n" + b"0" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200


def _cliente(db):
    c = m.Cliente(nombre="Laura Gómez")
    db.add(c)
    db.commit()
    return c


def _subir(nav, url, contenido, mime="application/pdf", nombre="presupuesto.pdf", tipo="presupuesto_pdf"):
    return nav.post(url, {"tipo": tipo, "descripcion": "Prueba"},
                    files={"archivo": (nombre, io.BytesIO(contenido), mime)})


def test_validar_por_firma_y_tamano(monkeypatch):
    drive.validar(PDF[:8], "application/pdf", len(PDF))
    with pytest.raises(drive.ArchivoNoValido):
        drive.validar(b"MZ\x90\x00", "application/pdf", 100)  # un .exe disfrazado de PDF
    with pytest.raises(drive.ArchivoNoValido):
        drive.validar(b"<html>", "text/html", 100)
    monkeypatch.setattr(drive.config, "DRIVE_MAX_MB", 1)
    with pytest.raises(drive.ArchivoNoValido):
        drive.validar(PDF[:8], "application/pdf", 2 * 1024 * 1024)


def test_subir_abrir_y_desvincular(db, entrar, drive_falso):
    cliente = _cliente(db)
    nav = entrar()
    r = _subir(nav, f"/admin/clientes/{cliente.id}/archivos", PDF)
    assert r.status_code == 303 and "msg=subido" in r.headers["location"]
    doc = db.query(m.Documento).one()
    assert (doc.entidad, doc.entidad_id, doc.drive_file_id) == ("cliente", cliente.id, "file-1")
    assert ("Presupuestos", None) in drive_falso.carpetas

    r = nav.get(f"/admin/archivos/{doc.id}")
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert "presupuesto.pdf" in nav.get(f"/admin/clientes/{cliente.id}").text

    assert nav.post(f"/admin/archivos/{doc.id}/borrar").status_code == 303
    assert drive_falso.papelera == ["file-1"] and db.query(m.Documento).count() == 0


def test_foto_otro_va_a_la_carpeta_del_cliente(db, entrar, drive_falso):
    cliente = _cliente(db)
    _subir(entrar(), f"/admin/clientes/{cliente.id}/archivos", PNG, "image/png", "obra.png", "otro")
    db.refresh(cliente)
    assert cliente.drive_folder_id
    assert (f"{cliente.id:05d} - Laura Gómez", drive_falso.carpeta("Clientes")) in drive_falso.carpetas


def test_archivo_no_permitido_no_se_sube(db, entrar, drive_falso):
    cliente = _cliente(db)
    r = _subir(entrar(), f"/admin/clientes/{cliente.id}/archivos", b"MZ\x90\x00" * 50,
               nombre="factura.pdf")
    assert "msg=tipo_no_valido" in r.headers["location"]
    assert drive_falso.archivos == {} and db.query(m.Documento).count() == 0


def test_editor_sube_pero_no_desvincula(db, entrar, drive_falso):
    cliente = _cliente(db)
    nav = entrar("editor@example.com", "editor")
    _subir(nav, f"/admin/clientes/{cliente.id}/archivos", PDF)
    doc = db.query(m.Documento).one()
    assert nav.post(f"/admin/archivos/{doc.id}/borrar").status_code == 403
    assert drive_falso.papelera == []


def test_no_borra_registros_con_archivos(db, entrar, drive_falso):
    cliente = _cliente(db)
    nav = entrar()
    _subir(nav, f"/admin/clientes/{cliente.id}/archivos", PDF)
    r = nav.post(f"/admin/clientes/{cliente.id}/borrar")
    assert r.status_code == 409 and db.query(m.Cliente).count() == 1


def test_drive_sin_configurar_avisa(db, entrar, monkeypatch):
    monkeypatch.setattr(drive.config, "DRIVE_ROOT_FOLDER_ID", "")
    cliente = _cliente(db)
    r = _subir(entrar(), f"/admin/clientes/{cliente.id}/archivos", PDF)
    assert "msg=drive_no_configurado" in r.headers["location"]


def test_nombre_seguro():
    assert nombre_seguro("../../etc/passwd") == "passwd"
    assert nombre_seguro("C:\\fotos\\obra 1.jpg") == "obra 1.jpg"
    assert nombre_seguro("") == "archivo"


def test_subir_backup_y_limpiar_antiguas(tmp_path, monkeypatch, drive_falso):
    from scripts import subir_backup

    copia = tmp_path / "bd-2026-11-10.sql.gz"
    copia.write_bytes(b"\x1f\x8b" + b"0" * 500)
    assert subir_backup.main([str(copia), "--dias", "0"]) == 0
    assert drive_falso.archivos["file-1"]["name"] == "bd-2026-11-10.sql.gz"
    assert drive_falso.archivos["file-1"]["carpeta"] == drive_falso.carpeta("Copias BD")

    monkeypatch.setattr(drive, "listar", lambda _: [
        {"id": "viejo", "name": "bd-2026-09-01.sql.gz", "createdTime": "2026-09-01T03:15:00Z"},
        {"id": "nuevo", "name": "bd-2026-11-09.sql.gz", "createdTime": "2026-11-09T03:15:00Z"},
        {"id": "ajeno", "name": "notas.txt", "createdTime": "2026-01-01T00:00:00Z"},
    ])
    retiradas = subir_backup.limpiar_antiguas(30, ahora=datetime(2026, 11, 10, tzinfo=timezone.utc))
    assert retiradas == ["bd-2026-09-01.sql.gz"] and drive_falso.papelera == ["viejo"]


def test_subir_backup_rechaza_copia_vacia(tmp_path, drive_falso):
    from scripts import subir_backup

    vacia = tmp_path / "bd-2026-11-10.sql.gz"
    vacia.write_bytes(b"")
    assert subir_backup.main([str(vacia)]) == 1 and drive_falso.archivos == {}
