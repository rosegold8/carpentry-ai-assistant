from urllib.parse import parse_qs, urlparse

from carpinteria.whatsapp import enlace_whatsapp, telefono_whatsapp


def test_telefonos_venezolanos_y_extranjeros():
    assert telefono_whatsapp("0414-123.45.67") == "584141234567"
    assert telefono_whatsapp("0212 555 1234") == "582125551234"
    assert telefono_whatsapp("414 1234567") == "584141234567"
    assert telefono_whatsapp("+58 414 1234567") == "584141234567"
    assert telefono_whatsapp("0034 600 11 22 33") == "34600112233"
    assert telefono_whatsapp("+34 600 112 233") == "34600112233"


def test_telefonos_no_validos():
    for texto in (None, "", "123", "sin teléfono", "+1 234"):
        assert telefono_whatsapp(texto) is None


def test_enlace_lleva_el_mensaje_codificado():
    url = enlace_whatsapp("0414 1234567", "Hola María\nTotal: 1.200,00 USD & más")
    partes = urlparse(url)
    assert partes.netloc == "web.whatsapp.com"
    q = parse_qs(partes.query)
    assert q["phone"] == ["584141234567"]
    assert q["text"] == ["Hola María\nTotal: 1.200,00 USD & más"]
