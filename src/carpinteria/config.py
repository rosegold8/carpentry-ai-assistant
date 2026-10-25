"""Configuración leída desde variables de entorno (archivo .env)."""

import os

from dotenv import load_dotenv

# Carga las variables del archivo .env si existe. El .env NUNCA se sube a GitHub.
load_dotenv()

# Cualquier proveedor compatible con la API de OpenAI sirve. Por defecto usamos
# Groq, que tiene un plan gratuito: la clave se crea en https://console.groq.com/keys
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
# Modelo a usar; se puede cambiar en el .env sin tocar el código.
MODELO = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1024"))
