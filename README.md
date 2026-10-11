# 🪵 Asistente de IA para una Carpintería

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20REST-009688?logo=fastapi&logoColor=white)
![Claude](https://img.shields.io/badge/IA-Claude%20(Anthropic)-D97757)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

Asistente virtual para **Carpintería El Roble Dorado**, un taller ficticio de muebles a medida.
Responde preguntas del negocio y genera **cotizaciones exactas** a partir de peticiones en lenguaje natural como:

> *"Quiero una mesa de roble de 2 m por 1 m y 4 sillas de pino"*

El proyecto muestra cómo integrar un modelo de lenguaje (Claude, de Anthropic) en una aplicación real de Python:
contexto con datos del negocio, **tool use** (el modelo llama funciones de Python), una **API REST** con FastAPI
y **pruebas automáticas** que no gastan créditos.

## ✨ Qué hace

| Endpoint | Descripción |
|---|---|
| `POST /preguntar` | Responde dudas del negocio: horarios, materiales, garantías, formas de pago. |
| `POST /cotizar` | Interpreta la petición, calcula el precio con herramientas y devuelve el desglose. |
| `GET /salud` | Comprueba que la API está activa. |

Ejemplo de respuesta de `/cotizar`:

```json
{
  "respuesta": "¡Claro! Una mesa de roble de 2 m x 1 m cuesta 405 USD y está lista en 10 días...",
  "cotizaciones": [
    {
      "producto": "mesa", "material": "roble", "medidas": "2 m x 1 m", "cantidad": 1,
      "madera_necesaria_m2": 3.0, "costo_material": 255.0, "mano_de_obra": 150,
      "precio_unitario": 405.0, "total": 405.0, "moneda": "USD", "dias_entrega": 10
    }
  ],
  "total": 405.0
}
```

## 🧠 Arquitectura

```mermaid
flowchart LR
    U[Cliente] -->|POST /cotizar| API[FastAPI]
    API --> A[AsistenteCarpinteria]
    A -->|prompt + catálogo + herramientas| C[Claude API]
    C -->|tool_use: calcular_precio| A
    A --> H[herramientas.py]
    H --> D[(data/catalogo.json)]
    H -->|resultado exacto| A
    A -->|tool_result| C
    C -->|respuesta final| A
    A --> API --> U
```

**¿Por qué tool use?** Los modelos de lenguaje no son buenos haciendo cuentas. En lugar de pedirle a la IA que
"calcule" el precio, le damos una función `calcular_precio()` en Python. El modelo decide cuándo usarla y con
qué argumentos, nosotros la ejecutamos y le devolvemos el resultado. Así el texto es natural y los números son exactos.

## 📁 Estructura

```
carpinteria-ai-assistant/
├── data/
│   └── catalogo.json        # Catálogo ficticio: materiales, productos, políticas
├── src/carpinteria/
│   ├── api.py               # Endpoints FastAPI
│   ├── asistente.py         # Núcleo de IA y ciclo de tool use
│   ├── herramientas.py      # Funciones que el modelo puede llamar
│   ├── catalogo.py          # Carga del catálogo
│   └── config.py            # Variables de entorno
├── tests/                   # Pruebas con pytest (la IA se simula con un mock)
├── .env.example
├── requirements.txt
└── pyproject.toml
```

## 🚀 Cómo ejecutarlo

```bash
# 1. Clonar el repositorio
git clone https://github.com/rosegold8/carpinteria-ai-assistant.git
cd carpinteria-ai-assistant

# 2. Crear y activar un entorno virtual
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar la clave de API
cp .env.example .env             # y edita .env con tu ANTHROPIC_API_KEY

# 5. Levantar la API
uvicorn carpinteria.api:app --reload --app-dir src
```

Abre **http://localhost:8000** para usar la **interfaz web** (chat para cotizar y preguntar).

La documentación automática de FastAPI está en **http://localhost:8000/docs** para probar los endpoints desde el navegador (documentación automática de FastAPI).

También desde la terminal:

```bash
curl -X POST http://localhost:8000/cotizar \
  -H "Content-Type: application/json" \
  -d '{"peticion": "Quiero un librero de cedro de 1.8 m de alto por 0.9 m de ancho"}'
```

## 🧪 Pruebas

```bash
pytest -v
```

Las pruebas usan un **cliente falso** de Anthropic, así que corren sin conexión y sin gastar créditos.
Cubren el cálculo de precios, el manejo de errores, el ciclo de tool use y los endpoints HTTP.
Se ejecutan automáticamente en cada push con GitHub Actions.

## 🛠️ Lo que aprendí

- Diseñar prompts de sistema con contexto del negocio.
- Implementar **tool use** (function calling) con la API de Anthropic.
- Construir una API REST con **FastAPI** y validar datos con **Pydantic**.
- Escribir pruebas con **pytest** usando mocks e inyección de dependencias.
- Manejar secretos con variables de entorno (`.env`).

## 🔮 Próximas mejoras

- Historial de conversación para preguntas de seguimiento.
- Generar la cotización en PDF.

## 📄 Licencia

MIT. Proyecto con fines educativos; la carpintería y sus datos son ficticios.
