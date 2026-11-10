# Imagen de la app (web pública + panel /admin). No lleva ningún secreto:
# .env, contraseñas de la BD y el token de Drive se montan al ejecutar.
FROM python:3.12-slim

# Evita archivos .pyc, muestra los logs al instante y permite importar `carpinteria`
# desde scripts y Alembic (python -m scripts.crear_admin, alembic upgrade head).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Instala dependencias primero para aprovechar la caché de Docker.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY data/ ./data/
COPY migrations/ ./migrations/
COPY alembic.ini .
COPY scripts/ ./scripts/

# Usuario sin privilegios (uid 1000: dueño del token de Drive en el VPS).
RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000

# docker rollout espera a que el contenedor nuevo esté sano antes de retirar el viejo.
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=2)"

# --forwarded-allow-ips "*" es seguro porque el puerto 8000 no se publica: solo Caddy llega a la app.
CMD ["uvicorn", "carpinteria.api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
