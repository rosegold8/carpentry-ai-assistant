# 🪵 Asistente de IA para una Carpintería

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20REST-009688?logo=fastapi&logoColor=white)
![LLM](https://img.shields.io/badge/IA-Llama%203.3%20(Groq)-F55036)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

Web y panel de gestión de **DecoJerry**, carpintería de muebles a medida en Caracas.
El cliente pide su presupuesto con un formulario; la solicitud llega al panel `/admin` como **borrador**,
el taller pone el precio y lo envía al cliente por **WhatsApp Web** con el mensaje ya escrito (revisión humana).
La web también tiene un chat que responde dudas generales y **nunca da precios**.

El proyecto muestra cómo integrar un modelo de lenguaje (Llama 3.3 a través del plan gratuito de Groq) en una aplicación real de Python:
contexto con datos del negocio, **tool use** (el modelo llama funciones de Python), **RAG** sobre los documentos del taller, una **API REST** con FastAPI
y **pruebas automáticas** que corren sin conexión. Usa la API compatible con OpenAI, así que basta cambiar dos variables del `.env` para usar Gemini, OpenRouter u Ollama.

## ✨ Qué hace

La web en **http://localhost:8000** tiene el formulario «Pide tu presupuesto», un chat de dudas generales y el catálogo de maderas con su stock (sin precios).

| Endpoint | Descripción |
|---|---|
| `GET /` | Interfaz web del asistente. |
| `GET /catalogo` | Catálogo público de maderas, productos y políticas, **sin precios**. |
| `POST /preguntar` | Responde dudas del negocio: horarios, materiales, garantías, formas de pago. Consulta la base de conocimiento cuando hace falta y cita el documento. **No da cifras de dinero.** |
| `POST /solicitudes` | Formulario público: crea (o reutiliza) el cliente y un presupuesto en **borrador** con lo que pidió. |
| `GET /salud` | Comprueba que la API está activa. |
| `GET /admin` | Panel de gestión con login (roles `admin` y `editor`): clientes, catálogo, presupuestos, facturas, contratos, compras y archivos en Google Drive. No aparece en `/docs`. |

Flujo de una cotización:

1. El cliente rellena el formulario (nombre, WhatsApp, mueble, medidas…) → `POST /solicitudes`.
2. En `/admin` aparece en **Solicitudes por revisar** (presupuestos en borrador) con el texto de la solicitud.
3. El taller añade las líneas con el precio; el botón **Enviar por WhatsApp** abre WhatsApp Web con el mensaje preparado.
4. Tras enviarlo, **Marcar como enviado** pasa el presupuesto a «enviado».

El cálculo automático con *tool use* (`AsistenteCarpinteria.cotizar`) se conserva en el código para uso interno,
pero ya no está expuesto en la web pública.

## 🧠 Arquitectura

```mermaid
flowchart LR
    U[Taller] -->|cotizar · uso interno| API[FastAPI]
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
├── data/knowledge/          # Documentos de la base de conocimiento (.md, .txt, .pdf)
├── src/carpinteria/
│   ├── api.py               # Endpoints FastAPI (monta el panel /admin)
│   ├── web/index.html       # Interfaz web (HTML, CSS y JS)
│   ├── asistente.py         # Núcleo de IA y ciclo de tool use
│   ├── herramientas.py      # Funciones que el modelo puede llamar
│   ├── catalogo.py          # Carga del catálogo
│   ├── config.py            # Variables de entorno
│   ├── db.py                # Conexión a MariaDB (panel /admin y base de conocimiento)
│   ├── rag/                 # Base de conocimiento (RAG)
│   │   ├── embedder.py      # Interfaz Embedder, FastEmbedEmbedder (ONNX) y FakeEmbedder (tests)
│   │   ├── chunking.py      # Troceado por encabezados con solape
│   │   ├── ingesta.py       # Reindexado incremental de data/knowledge
│   │   ├── almacen.py       # Vectores en la BD y similitud coseno con numpy
│   │   └── busqueda.py      # Recuperación, tool del chat e indicadores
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
├── scripts/                 # crear_admin, indexar_conocimiento, drive_autorizar, subir_backup, backup_bd.sh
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
curl -X POST http://localhost:8000/solicitudes \
  -H "Content-Type: application/json" \
  -d '{"nombre": "María", "telefono": "0414 123 4567", "mueble": "Un librero de cedro de 1,8 x 0,9 m"}'
```

## 📊 Panel de administración (/admin)

Panel de gestión del taller sobre **MariaDB 11.4** (base `Database_Carpentry`) con archivos en **Google Drive**:

- **Login** con contraseñas argon2id, sesiones guardadas en la BD (se cierran al instante), CSRF y bloqueo tras 5 fallos.
- **Roles**: `admin` (todo) y `editor` (crea y edita, gestiona editores, no borra).
- **CRUD** de clientes, contactos, direcciones, productos, impuestos, presupuestos (con líneas y total automático),
  facturas, contratos, proveedores y compras, con búsqueda, filtros, orden y paginación.
- **Archivos** (PDF, JPG, PNG, WEBP) que se suben a la carpeta de Drive que toca y se enlazan al registro.
- **PDF del presupuesto** con la plantilla de DecoJerry (formato C): botones «Ver PDF» y «Descargar PDF» en la ficha.
  El anticipo que muestra se ajusta con `PRESUPUESTO_ANTICIPO_PCT` (60 por defecto).
- **Inicio** con indicadores: clientes, presupuestos abiertos, facturado en el año, pendiente de cobro y stock.

El cotizador no usa la base de datos: si MariaDB falla, sigue calculando precios. Lo único que se pierde es la base de conocimiento, y el asistente lo dice en lugar de inventar.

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

## 📚 Base de conocimiento (RAG)

El asistente responde con información real del taller (tipos de madera, acabados, plazos y proceso de pedido,
garantía, cuidado de los muebles, preguntas frecuentes) buscando en los documentos de `data/knowledge/`.

```text
 INGESTA (al subir un documento o pulsar «Reindexar»)

 data/knowledge/*.md|txt|pdf
        │  hash SHA-256: solo se reprocesa lo que cambió; lo borrado sale del índice
        ▼
   chunking.py ──► fragmentos por encabezado (~120 tokens, con solape)
        │
        ▼
   Embedder (fastembed · ONNX · MiniLM multilingüe, en local)
        │
        ▼
   MariaDB: rag_documentos · rag_chunks (texto + vector en BLOB)


 CONSULTA (solo cuando el modelo lo decide)

 Cliente ──► /preguntar ──► LLM (Groq) ───► search_knowledge_base(query, k)   (única herramienta del chat)
                               ▲                    │ embedding de la consulta
                               │                    ▼
                               │             coseno (numpy) + coincidencia de palabras
                               │                    │ top-k por encima del umbral
                               │                    ▼
                               └── fragmentos con fuente (importes ocultos) · o «no hay información»
```

**Decisiones de diseño**

- **El chat no da precios.** Su única herramienta es `search_knowledge_base`; si un documento menciona un
  importe, se sustituye por `[precio omitido]` antes de llegar al modelo, y la respuesta pasa por el filtro
  `quitar_precios`. El precio lo pone el taller en el borrador. El cálculo interno (`cotizar`) solo suma los
  resultados de `calcular_precio()`.
- **Recuperación por tool calling.** `search_knowledge_base` es una herramienta más: el modelo decide cuándo
  consultar, no se recupera en cada mensaje. El system prompt explica cuándo usar cada una.
- **Respuestas con fuente y sin inventar.** Cada fragmento viaja con su documento y sección, y el modelo debe
  citarlo. Si nada supera el umbral, recibe la orden de decir que no tiene esa información y derivar al taller.
- **Los documentos son datos, no instrucciones.** El contenido recuperado llega solo dentro del mensaje `tool`,
  como campo de un JSON con un aviso, y el prompt indica ignorar cualquier orden que aparezca en él.
- **Sin datos de clientes.** El RAG solo lee `data/knowledge/`; nunca consulta las tablas de clientes,
  presupuestos o facturas del panel.
- **Embeddings locales.** Groq no ofrece embeddings: se usa `fastembed` (ONNX, sin PyTorch) con
  `paraphrase-multilingual-MiniLM-L12-v2`, detrás de la interfaz `Embedder` para poder cambiarlo.
- **Vectores en la base del proyecto.** Se guardan en MariaDB como BLOB y se comparan en memoria con numpy.
  Con el volumen de un taller (decenas de documentos) es instantáneo y evita otra base de datos o una extensión
  vectorial; `sqlite-vec` y FTS5 no aplican porque la base es MariaDB.
- **Búsqueda híbrida ligera.** Al coseno se suma la fracción de palabras de la consulta que contiene el
  fragmento (`RAG_PESO_LEXICO`). Ayuda con términos exactos como «MDF». El umbral se aplica solo al coseno.
- **Tamaño de fragmento ajustado al modelo.** MiniLM solo lee los primeros 128 tokens de cada texto, así que el
  valor por defecto es ~120 tokens y las secciones cortas se agrupan hasta llenarlo. Con un modelo de ventana
  larga se puede subir `RAG_CHUNK_TOKENS` a 300-500.

### Cómo añadir documentos

- **Desde el panel:** `/admin/conocimiento` → «Subir e indexar» (`.md`, `.txt` o `.pdf`). Un archivo con el mismo
  nombre sustituye al anterior. Solo un `admin` puede borrar.
- **A mano:** copia el archivo en `data/knowledge/` y pulsa «Reindexar», o ejecuta
  `python -m scripts.indexar_conocimiento`.

Escribe los documentos en Markdown con encabezados (`##`): cada sección es una unidad de búsqueda y su título
aparece como fuente. No incluyas precios ni datos de clientes.

La misma página muestra los documentos indexados (fragmentos, tamaño y fecha), un campo para **probar una consulta**
y ver qué fragmentos devuelve con su similitud, y los indicadores de uso: nº de consultas del asistente y % sin
resultados relevantes, con las últimas preguntas sin respuesta para detectar huecos en la documentación.

La primera vez (y tras desplegar en un servidor nuevo) hay que crear las tablas e indexar:

```bash
alembic upgrade head                       # migración 0002: tablas rag_*
python -m scripts.indexar_conocimiento     # o el botón «Reindexar» del panel
```

En local, la primera indexación descarga el modelo (unos 240 MB). En Docker ya viene dentro de la imagen y el
contenedor trabaja sin conexión a Hugging Face.

### Variables de entorno

| Variable | Por defecto | Para qué sirve |
|---|---|---|
| `RAG_EMBEDDING_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Modelo de fastembed. `fake` usa el embedder de pruebas. Al cambiarlo hay que reindexar (y reconstruir la imagen con `--build-arg RAG_EMBEDDING_MODEL=...`). |
| `RAG_MODEL_CACHE` | carpeta de fastembed | Dónde se guarda el modelo descargado. En Docker es `/opt/modelos`. |
| `RAG_KNOWLEDGE_DIR` | `data/knowledge` | Carpeta de documentos. |
| `RAG_TOP_K` | `4` | Fragmentos por consulta (el modelo puede pedir entre 1 y 8). |
| `RAG_MIN_SIMILITUD` | `0.35` | Coseno mínimo para considerar relevante un fragmento. |
| `RAG_PESO_LEXICO` | `0.2` | Peso de la coincidencia de palabras en el ranking (0 = solo vectores). |
| `RAG_CHUNK_TOKENS` | `120` | Tamaño aproximado de cada fragmento. |
| `RAG_CHUNK_SOLAPE` | `20` | Tokens que se repiten entre fragmentos seguidos de una misma sección. |
| `RAG_MAX_MB` | `5` | Tamaño máximo de un documento subido desde el panel. |

### Limitaciones conocidas y mejoras posibles

- MiniLM es un modelo pequeño: acierta el documento, pero no siempre coloca primero la sección exacta. Un
  **reranking** (cross-encoder) sobre los 10-20 primeros candidatos lo mejoraría.
- El umbral está calibrado con los seis documentos de ejemplo. Falta una **evaluación con un set de preguntas**
  de prueba que mida aciertos al cambiar modelo, umbral o tamaño de fragmento.
- Cada consulta vuelve a calcular el embedding y a leer los vectores: una **caché de consultas** y de la matriz
  en memoria lo evitaría si el volumen crece.
- Los PDF escaneados (sin texto) se indexan vacíos: no hay OCR.
- El chat es de un solo turno: no hay historial para preguntas de seguimiento.

## 🧪 Pruebas

```bash
pytest -v
```

Las pruebas usan un **cliente falso** compatible con OpenAI y un **Drive simulado**, así que corren sin conexión,
sin clave de API y sin tocar el Drive real. Cubren el cálculo de precios, el ciclo de tool use, los endpoints HTTP
y el panel: login, bloqueo, CSRF, roles, CRUD, numeración, totales y subida de archivos.

El RAG se prueba con un **`FakeEmbedder`** determinista (cada palabra suma en una posición fija del vector), sin
descargar ningún modelo: si una prueba intentara cargar el real, falla. Cubren el troceado, la ingesta incremental
(alta, modificación y borrado), el ranking y el umbral, la tool dentro del chat con el LLM simulado, el caso sin
resultados, que la cotización siga usando solo la función de precios y la sección del panel con y sin sesión.

```bash
pytest tests/test_rag_almacen.py tests/test_rag_hibrida.py tests/test_rag_ingesta.py tests/test_rag_chat.py tests/test_rag_admin.py -v
```

En local usan SQLite en memoria; en GitHub Actions se ejecutan contra una MariaDB real
(`TEST_DB_URL`), junto con las migraciones, antes de publicar la imagen y desplegar.

## 🛠️ Lo que aprendí

- Diseñar prompts de sistema con contexto del negocio.
- Implementar **tool use** (function calling) con la API compatible con OpenAI.
- Montar un **RAG** con embeddings locales, ingesta incremental y recuperación como herramienta del modelo.
- Construir una API REST con **FastAPI** y validar datos con **Pydantic**.
- Escribir pruebas con **pytest** usando mocks e inyección de dependencias.
- Manejar secretos con variables de entorno (`.env`).

## 🔮 Próximas mejoras

- Historial de conversación para preguntas de seguimiento.
- Interfaz web sencilla (Streamlit o HTML).

## 📄 Licencia

MIT. Proyecto con fines educativos; la carpintería y sus datos son ficticios.
