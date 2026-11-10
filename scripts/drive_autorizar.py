"""Autoriza una sola vez el acceso al Drive del negocio y guarda el refresh token.

Ejecútalo en TU PC (abre el navegador), nunca en el VPS:
    python scripts/drive_autorizar.py
Necesita secrets/client_secret.json (cliente OAuth "App de escritorio" de Google Cloud).
Resultado: secrets/google_token.json, que luego se copia al VPS.
"""

from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive"]
CLIENTE = Path("secrets/client_secret.json")
TOKEN = Path("secrets/google_token.json")

if not CLIENTE.exists():
    raise SystemExit(f"No encuentro {CLIENTE}. Descárgalo de Google Cloud (Clients → App de escritorio).")

flujo = InstalledAppFlow.from_client_secrets_file(str(CLIENTE), SCOPES)
credenciales = flujo.run_local_server(port=0, access_type="offline", prompt="consent")
if not credenciales.refresh_token:
    raise SystemExit("Google no devolvió refresh token. Quita el acceso en "
                     "https://myaccount.google.com/permissions y vuelve a intentarlo.")
TOKEN.write_text(credenciales.to_json(), encoding="utf-8")
print(f"Token guardado en {TOKEN}. Cópialo al VPS (ver la guía, punto 6).")
