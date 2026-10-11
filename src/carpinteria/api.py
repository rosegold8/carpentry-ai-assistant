"""API REST con FastAPI. Documentación automática en http://localhost:8000/docs"""

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .asistente import AsistenteCarpinteria

app = FastAPI(
    title="Asistente de IA - Carpintería El Roble Dorado",
    description="Responde preguntas del negocio y genera cotizaciones de muebles a medida con Claude.",
    version="1.0.0",
)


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


# --- Endpoints ---

@app.get("/", include_in_schema=False)
def inicio() -> FileResponse:
    """Interfaz web del asistente."""
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/salud")
def salud() -> dict:
    """Comprueba que la API está funcionando."""
    return {"estado": "ok"}


@app.post("/preguntar", response_model=RespuestaPregunta)
def preguntar(datos: Pregunta, asistente: AsistenteCarpinteria = Depends(obtener_asistente)):
    """Pregunta general sobre la carpintería: horarios, materiales, garantías..."""
    return {"respuesta": asistente.preguntar(datos.pregunta)}


@app.post("/cotizar", response_model=Cotizacion)
def cotizar(datos: PeticionCotizacion, asistente: AsistenteCarpinteria = Depends(obtener_asistente)):
    """Genera una cotización a partir de una petición en lenguaje natural."""
    return asistente.cotizar(datos.peticion)
