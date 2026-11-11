"""Configuración leída desde variables de entorno (archivo .env)."""

import os

from dotenv import load_dotenv

# Carga las variables del archivo .env si existe. El .env NUNCA se sube a GitHub.
load_dotenv()


def _bool(nombre: str, defecto: str) -> bool:
    return os.getenv(nombre, defecto).strip().lower() in ("1", "true", "yes", "si", "sí")


# --- Modelo de IA (parte pública) ---
# Cualquier proveedor compatible con la API de OpenAI sirve. Por defecto usamos
# Groq, que tiene un plan gratuito: la clave se crea en https://console.groq.com/keys
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
# Modelo a usar; se puede cambiar en el .env sin tocar el código.
MODELO = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1024"))

# --- Base de datos MariaDB (solo la usa el panel /admin) ---
# DB_URL permite pasar una URL completa de SQLAlchemy (por ejemplo en pruebas);
# si está vacía, la URL se construye con las variables DB_*.
DB_URL = os.getenv("DB_URL", "")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "Database_Carpentry")
DB_USER = os.getenv("DB_USER", "carp_app")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_SSL_CA = os.getenv("DB_SSL_CA", "")  # ruta al CA solo si la BD está en otra máquina

# --- Panel /admin ---
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
COOKIE_SECURE = _bool("COOKIE_SECURE", "true")  # en local sin HTTPS: false
ADMIN_HOST = os.getenv("ADMIN_HOST", "")  # p. ej. carpinteria.tudominio.com

# --- Google Drive ---
DRIVE_ROOT_FOLDER_ID = os.getenv("DRIVE_ROOT_FOLDER_ID", "")
GOOGLE_TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "secrets/google_token.json")
DRIVE_MAX_MB = int(os.getenv("DRIVE_MAX_MB", "20"))
DRIVE_BACKUP_DIAS = int(os.getenv("DRIVE_BACKUP_DIAS", "30"))  # copias de la BD que se guardan en Drive
