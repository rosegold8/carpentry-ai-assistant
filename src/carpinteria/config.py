"""Configuración leída desde variables de entorno (archivo .env)."""

import os

from dotenv import load_dotenv

# Carga las variables del archivo .env si existe. El .env NUNCA se sube a GitHub.
load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# Modelo de Claude a usar; se puede cambiar en el .env sin tocar el código.
MODELO = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1024"))
