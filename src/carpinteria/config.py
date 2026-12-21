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

# --- Base de conocimiento (RAG) ---
# Modelo local de embeddings (fastembed/ONNX, multilingüe). "fake" usa un embedder
# determinista sin red, pensado para pruebas y desarrollo.
RAG_EMBEDDING_MODEL = os.getenv("RAG_EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
RAG_MODEL_CACHE = os.getenv("RAG_MODEL_CACHE", "")  # carpeta del modelo descargado; vacío = la de fastembed
RAG_KNOWLEDGE_DIR = os.getenv("RAG_KNOWLEDGE_DIR", "data/knowledge")  # relativa a la raíz del repo o absoluta
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "4"))  # fragmentos que se devuelven por consulta
RAG_MIN_SIMILITUD = float(os.getenv("RAG_MIN_SIMILITUD", "0.35"))  # coseno mínimo para dar un fragmento por relevante
# Búsqueda híbrida: cuánto suma al ranking que el fragmento contenga las palabras de la consulta (0 = solo vectores).
RAG_PESO_LEXICO = float(os.getenv("RAG_PESO_LEXICO", "0.2"))
# Tamaño aproximado de cada fragmento. El modelo por defecto solo lee los primeros 128 tokens de un texto,
# así que fragmentos mayores se vectorizarían a medias; con un modelo de ventana larga se puede subir a 300-500.
RAG_CHUNK_TOKENS = int(os.getenv("RAG_CHUNK_TOKENS", "120"))
RAG_CHUNK_SOLAPE = int(os.getenv("RAG_CHUNK_SOLAPE", "20"))  # tokens que se repiten entre fragmentos seguidos
RAG_MAX_MB = int(os.getenv("RAG_MAX_MB", "5"))  # tamaño máximo de un documento subido desde /admin

# --- PDF del presupuesto ---
# Anticipo que se muestra en el PDF (el resto, contra entrega). Lo habitual en el taller es 60/40.
PRESUPUESTO_ANTICIPO_PCT = float((os.getenv("PRESUPUESTO_ANTICIPO_PCT") or "60"))

# --- Cotizador (BD aparte `cotizador_carpinteria`, SOLO LECTURA) ---
# El chatbot estima muebles y materiales con sus plantillas y precios.
# Si COTIZADOR_DB_PASSWORD está vacío, el chatbot sigue usando solo el catálogo.
COTIZADOR_DB_URL = os.getenv("COTIZADOR_DB_URL") or ""
COTIZADOR_DB_HOST = os.getenv("COTIZADOR_DB_HOST") or DB_HOST
COTIZADOR_DB_PORT = int(os.getenv("COTIZADOR_DB_PORT") or str(DB_PORT))
COTIZADOR_DB_NAME = os.getenv("COTIZADOR_DB_NAME") or "cotizador_carpinteria"
COTIZADOR_DB_USER = os.getenv("COTIZADOR_DB_USER") or "carp_cotizador_ro"
COTIZADOR_DB_PASSWORD = os.getenv("COTIZADOR_DB_PASSWORD") or ""
COTIZADOR_MONEDA = os.getenv("COTIZADOR_MONEDA") or "USD"
COTIZADOR_MARGEN_MATERIAL = float((os.getenv("COTIZADOR_MARGEN_MATERIAL") or "25"))  # % sobre el coste
COTIZADOR_MARGEN_MANO_OBRA = float((os.getenv("COTIZADOR_MARGEN_MANO_OBRA") or "30"))  # %
ESTIMADO_RANGO_PCT = float((os.getenv("ESTIMADO_RANGO_PCT") or "15"))  # el estimado se da como ±%
ESTIMADO_UMBRAL_DISTANCIA = float((os.getenv("ESTIMADO_UMBRAL_DISTANCIA") or "0.4"))  # >40 % de diferencia = a medida
RENDIMIENTO_ACABADO_M2_L = float((os.getenv("RENDIMIENTO_ACABADO_M2_L") or "10"))  # m2 por litro y mano
