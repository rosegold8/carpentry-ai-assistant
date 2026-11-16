"""API REST con FastAPI. Interfaz web en http://localhost:8000 y documentación en /docs"""

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import AuthenticationError, OpenAIError
from pydantic import BaseModel, Field

from . import config
from .admin import RUTA_ESTATICOS, cabeceras_admin
from .admin import router as router_admin
from .agentes.web import router as router_agentes
from .asistente import AsistenteCarpinteria
from .catalogo import cargar_catalogo

# Página web (HTML + CSS + JS en un solo archivo) que consume esta misma API,
# y sus imágenes (web/static, servidas en /static).
PAGINA_WEB = Path(__file__).parent / "web" / "index.html"
ESTATICOS_WEB = Path(__file__).parent / "web" / "static"

app = FastAPI(
    title="Asistente de IA - Carpintería DecoJerry",
    description="Responde preguntas del negocio y genera cotizaciones de muebles a medida con IA (Llama vía Groq).",
    version="1.0.0",
)
# Panel /admin (MariaDB + Drive). La BD solo se abre al visitar /admin, así que la
# parte pública sigue respondiendo aunque la base de datos no esté disponible.
app.mount("/admin/static", StaticFiles(directory=RUTA_ESTATICOS), name="admin_static")
app.include_router(router_admin)
# Vista de los logs .md de los agentes: solo con AGENTES_LOGS_WEB=true y desde localhost.
app.include_router(router_agentes)
app.middleware("http")(cabeceras_admin)
app.mount("/static", StaticFiles(directory=ESTATICOS_WEB), name="web_static")


# --- Modelos de entrada y salida (Pydantic valida los datos automáticamente) ---

class Pregunta(BaseModel):
    pregunta: str = Field(..., min_length=3, max_length=1000, examples=["¿Qué horario tienen los sábados?"])


class RespuestaPregunta(BaseModel):
    respuesta: str


class PeticionCotizacion(BaseModel):
    peticion: str = Field(..., min_length=3, max_length=1000, examples=["Quiero una mesa de roble de 2 m por 1 m"])


class Cotizacion(BaseModel):
    respuesta: str
    cotizaciones: list[dict]
    total: float


# --- Dependencia: crea el asistente una sola vez y lo reutiliza ---

@lru_cache
def obtener_asistente() -> AsistenteCarpinteria:
    return AsistenteCarpinteria()


# --- Errores del proveedor de IA: mensaje claro en lugar de un 500 genérico ---

@app.exception_handler(OpenAIError)
def error_de_ia(_: Request, error: OpenAIError) -> JSONResponse:
    if not config.LLM_API_KEY:
        detalle = "Falta la clave del modelo de IA. Copia .env.example como .env y pon tu LLM_API_KEY."
    elif isinstance(error, AuthenticationError):
        detalle = "La clave del modelo de IA no es válida. Revisa LLM_API_KEY en el archivo .env."
    else:
        detalle = "No se pudo contactar al modelo de IA. Inténtalo de nuevo en unos segundos."
    return JSONResponse(status_code=502, content={"detail": detalle})


# --- Endpoints ---

@app.get("/", include_in_schema=False)
def inicio() -> FileResponse:
    """Interfaz web del asistente."""
    return FileResponse(PAGINA_WEB)


@app.get("/salud")
def salud() -> dict:
    """Comprueba que la API está funcionando."""
    return {"estado": "ok"}


@app.get("/catalogo")
def catalogo() -> dict:
    """Catálogo del negocio: materiales con precio y stock, productos y políticas."""
    return cargar_catalogo()


@app.post("/preguntar", response_model=RespuestaPregunta)
def preguntar(datos: Pregunta, asistente: AsistenteCarpinteria = Depends(obtener_asistente)):
    """Pregunta general sobre la carpintería: horarios, materiales, garantías..."""
    return {"respuesta": asistente.preguntar(datos.pregunta)}


@app.post("/cotizar", response_model=Cotizacion)
def cotizar(datos: PeticionCotizacion, asistente: AsistenteCarpinteria = Depends(obtener_asistente)):
    """Genera una cotización a partir de una petición en lenguaje natural."""
    return asistente.cotizar(datos.peticion)
