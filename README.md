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
| `GET /admin` | Panel de gestión con login (roles `admin` y `editor`): clientes, catálogo, presupuestos, facturas, contratos, compras y archivos en Google Drive. No aparece en `/docs`. |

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
├── data/catalogo.json       # Catálogo ficticio: materiales, productos, políticas
├── src/carpinteria/
│   ├── api.py               # Endpoints FastAPI (monta el panel /admin)
│   ├── web/index.html       # Interfaz web (HTML, CSS y JS)
│   ├── asistente.py         # Núcleo de IA y ciclo de tool use
│   ├── herramientas.py      # Funciones que el modelo puede llamar
│   ├── catalogo.py          # Carga del catálogo
│   ├── config.py            # Variables de entorno
│   ├── db.py                # Conexión a MariaDB (solo la usa /admin)
│   └── admin/               # Panel /admin
│       ├── modelos.py       # Tablas (SQLAlchemy 2)
│       ├── recursos.py      # Definición del CRUD de cada tabla
│       ├── repositorio.py   # Listar, filtrar, validar, guardar y borrar
│       ├── seguridad.py     # Contraseñas argon2, sesiones, CSRF, intentos, roles
│       ├── drive.py         # Google Drive (OAuth con refresh token)
│       ├── rutas/           # login, panel, CRUD, usuarios, archivos
│       ├── templates/       # Jinja2
│       └── static/          # admin.css, admin.js
├── migrations/              # Alembic (esquema de la base)
├── db/init/                 # Usuarios de MariaDB con permisos mínimos (primer arranque)
├── db/seed/                 # 5 clientes ficticios e impuestos
├── scripts/                 # crear_admin, drive_autorizar, subir_backup, backup_bd.sh
├── deploy/                  # docker-compose.prod.yml y Caddyfile (VPS)
├── tests/                   # Pruebas con pytest (IA y Drive simulados)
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

## 📊 Panel de administración (/admin)

Panel de gestión del taller sobre **MariaDB 11.4** (base `Database_Carpentry`) con archivos en **Google Drive**:

- **Login** con contraseñas argon2id, sesiones guardadas en la BD (se cierran al instante), CSRF y bloqueo tras 5 fallos.
- **Roles**: `admin` (todo) y `editor` (crea y edita, gestiona editores, no borra).
- **CRUD** de clientes, contactos, direcciones, productos, impuestos, presupuestos (con líneas y total automático),
  facturas, contratos, proveedores y compras, con búsqueda, filtros, orden y paginación.
- **Archivos** (PDF, JPG, PNG, WEBP) que se suben a la carpeta de Drive que toca y se enlazan al registro.
- **Inicio** con indicadores: clientes, presupuestos abiertos, facturado en el año, pendiente de cobro y stock.

La web pública no usa la base de datos: si MariaDB falla, el asistente y el cotizador siguen funcionando.

**En local** (MariaDB instalada en Windows, con HeidiSQL):

```bash
cp .env.example .env                 # rellena DB_PASSWORD y pon COOKIE_SECURE=false
DB_USER=root DB_PASSWORD=... alembic upgrade head   # crea las tablas (usuario con permisos DDL)
python -m scripts.crear_admin --email tu-correo@example.com --nombre "Tu nombre"
uvicorn carpinteria.api:app --reload --app-dir src   # http://localhost:8000/admin
```

Los datos de ejemplo (5 clientes ficticios con correos `@example.com` y teléfonos `555-01XX`, e IVA) están en
`db/seed/clientes_ficticios.sql`. El despliegue en el VPS (Docker, Caddy, HTTPS, copias de seguridad y CI/CD)
está explicado paso a paso en `docs/panel-admin.md`.

## 🧪 Pruebas

```bash
pytest -v
```

Las pruebas usan un **cliente falso** compatible con OpenAI y un **Drive simulado**, así que corren sin conexión,
sin clave de API y sin tocar el Drive real. Cubren el cálculo de precios, el ciclo de tool use, los endpoints HTTP
y el panel: login, bloqueo, CSRF, roles, CRUD, numeración, totales y subida de archivos.
En local usan SQLite en memoria; en GitHub Actions se ejecutan contra una MariaDB real
(`TEST_DB_URL`), junto con las migraciones, antes de publicar la imagen y desplegar.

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
