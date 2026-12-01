"""Enlaces de WhatsApp Web con el mensaje ya escrito.

El panel no envía nada por su cuenta: abre WhatsApp Web con el chat del cliente y
el texto preparado, y la persona del taller revisa y pulsa «Enviar».
"""

import re
from urllib.parse import quote

PREFIJO_PAIS = "58"  # Venezuela


def telefono_whatsapp(telefono: str | None) -> str | None:
    """Pasa un teléfono escrito a mano al formato internacional que pide WhatsApp (solo dígitos).

    0414-123.45.67 → 584141234567 · +58 414 1234567 → 584141234567 · 0034 600... → 34600...
    Devuelve None si no parece un número válido.
    """
    if not telefono:
        return None
    internacional = telefono.strip().startswith("+")
    digitos = re.sub(r"\D", "", telefono)
    if digitos.startswith("00"):
        digitos, internacional = digitos[2:], True
    if not internacional:
        if len(digitos) == 11 and digitos.startswith("0"):      # 0414 1234567 (con el 0 nacional)
            digitos = PREFIJO_PAIS + digitos[1:]
        elif len(digitos) == 10 and not digitos.startswith("58"):  # 414 1234567
            digitos = PREFIJO_PAIS + digitos
    return digitos if 10 <= len(digitos) <= 15 else None


def enlace_whatsapp(telefono: str | None, mensaje: str) -> str | None:
    """URL de WhatsApp Web que abre el chat con `mensaje` escrito. None si el teléfono no sirve."""
    numero = telefono_whatsapp(telefono)
    if numero is None:
        return None
    return f"https://web.whatsapp.com/send?phone={numero}&text={quote(mensaje, safe='')}"
