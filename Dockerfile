# Imagen para ejecutar la API del asistente de carpintería (FastAPI + Uvicorn).
FROM python:3.12-slim

# Evita archivos .pyc y muestra los logs al instante.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Instala dependencias primero para aprovechar la caché de Docker.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia el código y el catálogo (catalogo.py lo busca en /app/data).
COPY src/ ./src/
COPY data/ ./data/

# Usuario sin privilegios.
# Puede escribir en data/ para crear clientes.db la primera vez que se abre /admin.
RUN useradd --create-home appuser && chown appuser /app/data
USER appuser

EXPOSE 8000

# Mismo comando del README, sin --reload y escuchando fuera del contenedor.
# La clave LLM_API_KEY se pasa al ejecutar (docker compose lee el .env).
CMD ["uvicorn", "carpinteria.api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
