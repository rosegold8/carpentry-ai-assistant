"""Subir, listar, descargar y enviar a la papelera archivos del Drive del negocio.

Usa OAuth con refresh token (secrets/google_token.json) de la cuenta dueña del Drive.
La app solo opera dentro de DRIVE_ROOT_FOLDER_ID y solo descarga archivos
registrados en la tabla `documentos`.
"""

from functools import lru_cache

from .. import config

SCOPES = ["https://www.googleapis.com/auth/drive"]
CARPETA_POR_TIPO = {
    "presupuesto_pdf": "Presupuestos",
    "factura_pdf": "Facturas",
    "contrato": "Contratos",
    "foto": "Fotos de trabajos",
}
CARPETA_COMPRAS = "Compras"
CARPETA_CLIENTES = "Clientes"
CARPETA_COPIAS = "Copias BD"
MIME_PERMITIDOS = {
    "application/pdf": b"%PDF",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG",
    "image/webp": b"RIFF",
}
CARPETA = "application/vnd.google-apps.folder"


class DriveNoConfigurado(RuntimeError):
    pass


class ArchivoNoValido(ValueError):
    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


def _drive():
    # Un cliente por llamada: googleapiclient no es seguro entre hilos.
    if not config.DRIVE_ROOT_FOLDER_ID:
        raise DriveNoConfigurado("Falta DRIVE_ROOT_FOLDER_ID en el .env")
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    try:
        cred = Credentials.from_authorized_user_file(config.GOOGLE_TOKEN_FILE, SCOPES)
    except (FileNotFoundError, IsADirectoryError) as error:
        raise DriveNoConfigurado(
            f"No se encuentra el token de Google en {config.GOOGLE_TOKEN_FILE}. "
            "Ejecuta scripts/drive_autorizar.py") from error
    return build("drive", "v3", credentials=cred, cache_discovery=False)


def _escapar(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("'", "\\'")


@lru_cache
def carpeta(nombre: str, padre: str | None = None) -> str:
    """ID de una subcarpeta por nombre; la crea si no existe (se cachea en memoria)."""
    padre = padre or config.DRIVE_ROOT_FOLDER_ID
    q = (f"name = '{_escapar(nombre)}' and '{_escapar(padre)}' in parents "
         f"and mimeType = '{CARPETA}' and trashed = false")
    drive = _drive()
    encontradas = drive.files().list(q=q, fields="files(id)", pageSize=1).execute()["files"]
    if encontradas:
        return encontradas[0]["id"]
    nueva = drive.files().create(body={"name": nombre, "mimeType": CARPETA, "parents": [padre]},
                                 fields="id").execute()
    return nueva["id"]


def validar(cabecera: bytes, mime: str, tamano: int) -> None:
    """Comprueba tipo (por la firma real del archivo, no solo la extensión) y tamaño."""
    firma = MIME_PERMITIDOS.get(mime)
    if firma is None or not cabecera.startswith(firma):
        raise ArchivoNoValido("tipo_no_valido", "Tipo de archivo no permitido (PDF, JPG, PNG o WEBP)")
    if tamano > config.DRIVE_MAX_MB * 1024 * 1024:
        raise ArchivoNoValido("muy_grande", f"El archivo supera {config.DRIVE_MAX_MB} MB")
    if tamano == 0:
        raise ArchivoNoValido("vacio", "El archivo está vacío")


def subir(archivo, nombre: str, mime: str, carpeta_id: str) -> dict:
    from googleapiclient.http import MediaIoBaseUpload

    media = MediaIoBaseUpload(archivo, mimetype=mime, resumable=True)
    return _drive().files().create(
        body={"name": nombre, "parents": [carpeta_id]}, media_body=media,
        fields="id, name, mimeType, size, webViewLink").execute()


def listar(carpeta_id: str) -> list[dict]:
    return _drive().files().list(
        q=f"'{_escapar(carpeta_id)}' in parents and trashed = false", orderBy="modifiedTime desc",
        fields="files(id, name, mimeType, size, modifiedTime, createdTime, webViewLink)", pageSize=100,
    ).execute()["files"]


def descargar(file_id: str) -> tuple[dict, bytes]:
    """Devuelve (metadatos, bytes). Solo se llama con IDs que existen en la tabla documentos."""
    drive = _drive()
    meta = drive.files().get(fileId=file_id, fields="name, mimeType").execute()
    contenido = drive.files().get_media(fileId=file_id).execute()
    return meta, contenido


def a_papelera(file_id: str) -> None:
    """Envía el archivo a la papelera de Drive (recuperable 30 días); nunca lo borra del todo."""
    _drive().files().update(fileId=file_id, body={"trashed": True}).execute()
