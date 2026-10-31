# 🪵 Asistente de IA para una Carpintería

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20REST-009688?logo=fastapi&logoColor=white)
![LLM](https://img.shields.io/badge/IA-Llama%203.3%20(Groq)-F55036)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

Asistente virtual para **Carpintería El Roble Dorado**, un taller ficticio de muebles a medida.
Responde preguntas del negocio y genera **cotizaciones exactas** a partir de peticiones en lenguaje natural como:

> *"Quiero una mesa de roble de 2 m por 1 m y 4 sillas de pino"*

El proyecto muestra cómo integrar un modelo de lenguaje (Llama 3.3 a través del plan gratuito de Groq) en una aplicación real de Python:
contexto con datos del negocio, **tool use** (el modelo llama funciones de Python), una **API REST** con FastAPI
y **pruebas automáticas** que corren sin conexión. Usa la API compatible con OpenAI, así que basta cambiar dos variables del `.env` para usar Gemini, OpenRouter u Ollama.

## ✨ Qué hace

La web en **http://localhost:8000** tiene un cotizador con desglose de precios, un chat con el taller y el catálogo de maderas con su stock.

| Endpoint | Descripción |
|---|---|
| `GET /` | Interfaz web del asistente. |
| `GET /catalogo` | Catálogo de maderas, productos y políticas. |
| `POST /preguntar` | Responde dudas del negocio: horarios, materiales, garantías, formas de pago. |
| `POST /cotizar` | Interpreta la petición, calcula el precio con herramientas y devuelve el desglose. |
| `GET /salud` | Comprueba que la API está activa. |
| `GET /admin` | Panel de administración: indicadores, altas por mes, stock de materiales, productos y clientes con buscador. |
| `GET /admin/resumen` | Los indicadores del panel en JSON. |
| `GET /admin/clientes` | Los clientes en JSON. |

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
    A -->|prompt + catálogo + herramientas| C[LLM API · Groq]
    C -->|tool_calls: calcular_precio| A
    A --> H[herramientas.py]
    H --> D[(data/catalogo.json)]
    H -->|resultado exacto| A
    A -->|resultado de la herramienta| C
    C -->|respuesta final| A
    A --> API --> U
```

**¿Por qué tool use?** Los modelos de lenguaje no son buenos haciendo cuentas. En lugar de pedirle a la IA que
"calcule" el precio, le damos una función `calcular_precio()` en Python. El modelo decide cuándo usarla y con
qué argumentos, nosotros la ejecutamos y le devolvemos el resultado. Así el texto es natural y los números son exactos.

## 📁 Estructura

```
carpentry-ai-assistant/
├── data/
│   ├── catalogo.json        # Catálogo ficticio: materiales, productos, políticas
│   └── clientes.sql         # Script SQLite: tabla clientes + 20 filas ficticias
├── src/carpinteria/
│   ├── api.py               # Endpoints FastAPI
│   ├── web/index.html       # Interfaz web (HTML, CSS y JS)
│   ├── admin.py             # Panel /admin: indicadores y endpoints
│   ├── templates/admin.html # Plantilla del panel (HTML + CSS, sin frameworks)
│   ├── clientes.py          # Acceso a la base SQLite de clientes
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
git clone https://github.com/rosegold8/carpentry-ai-assistant.git
cd carpentry-ai-assistant

# 2. Crear y activar un entorno virtual
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar la clave de API
cp .env.example .env             # y edita .env con tu LLM_API_KEY (gratis en console.groq.com)

# 5. Levantar la API
uvicorn carpinteria.api:app --reload --app-dir src
```

Abre **http://localhost:8000/docs** para probar los endpoints desde el navegador (documentación automática de FastAPI).

### Con Docker

```bash
cp .env.example .env             # pon tu LLM_API_KEY
docker compose up -d --build     # levanta el contenedor "carpinteria" en el puerto 8000
```
También desde la terminal:

```bash
curl -X POST http://localhost:8000/cotizar \
  -H "Content-Type: application/json" \
  -d '{"peticion": "Quiero un librero de cedro de 1.8 m de alto por 0.9 m de ancho"}'
```

## 🗄️ Base de datos de clientes (SQLite)

`data/clientes.sql` crea la tabla `clientes` y carga **20 clientes ficticios** (nombre, apellidos, correo,
teléfono, ciudad, fecha de registro y estado). Está escrito para **SQLite 3**. Los correos usan el dominio
reservado `example.com` y los teléfonos el rango `555-01XX`, reservado para ficción.

**Con DB Browser for SQLite:**

1. *Nueva base de datos* y guárdala como `data/clientes.db` (cierra el diálogo de crear tabla).
2. Pestaña *Ejecutar SQL*, abre `data/clientes.sql` y pulsa ▶ (o `Ctrl+Return`).
3. *Escribir cambios* (`Ctrl+S`). En *Hojas de datos* verás la tabla.

**Desde la terminal:** `sqlite3 data/clientes.db < data/clientes.sql`

**Desde la API:** no hace falta hacer nada. Al abrir **http://localhost:8000/admin** se crea `data/clientes.db`
con el script si aún no existe. La ruta se puede cambiar con la variable `CLIENTES_DB` en el `.env`.

## 📊 Panel de administración

`/admin` reúne en una sola página lo que necesita el dueño del taller:

- **Indicadores**: clientes, porcentaje de activos, altas del año y valor del inventario.
- **Altas de clientes por mes**: gráfico de barras en SVG generado en el servidor, sin librerías de JavaScript.
- **Stock de materiales** con aviso de *Reponer* por debajo de 15 m².
- **Productos a medida** con mano de obra y plazo de entrega.
- **Clientes** con buscador y filtro por estado.

Tiene modo oscuro automático y se adapta al móvil. Los cálculos están en `resumen_negocio()`, separados del HTML,
para poder probarlos y servirlos también como JSON en `/admin/resumen`.

> Es una demo sin autenticación. En producción habría que protegerlo (OAuth2, o HTTP Basic detrás de HTTPS).

![Panel de administración](docs/screenshots/admin.png)

![Panel de administración en modo oscuro](docs/screenshots/admin-oscuro.png)

## 🧪 Pruebas

```bash
pytest -v
```

Las pruebas usan un **cliente falso** compatible con OpenAI, así que corren sin conexión y sin clave de API.
Cubren el cálculo de precios, el manejo de errores, el ciclo de tool use y los endpoints HTTP.
Se ejecutan automáticamente en cada push con GitHub Actions.

## 🛠️ Lo que aprendí

- Diseñar prompts de sistema con contexto del negocio.
- Implementar **tool use** (function calling) con la API compatible con OpenAI.
- Construir una API REST con **FastAPI** y validar datos con **Pydantic**.
- Escribir pruebas con **pytest** usando mocks e inyección de dependencias.
- Manejar secretos con variables de entorno (`.env`).

## 🔮 Próximas mejoras

- Historial de conversación para preguntas de seguimiento.
- Generar la cotización en PDF.
- Interfaz web sencilla (Streamlit o HTML).

## 📄 Licencia

MIT. Proyecto con fines educativos; la carpintería y sus datos son ficticios.
