# Equipo de agentes del taller

Siete agentes especializados más un **orquestador** trabajan sobre un **expediente compartido** por trabajo. Se pasan el trabajo con **traspasos** (handoffs) de formato fijo, y cada conversación queda registrada en un **log `.md`**. Todo funciona sin conexión y sin claves de API: el enrutado y los cálculos son deterministas, y las acciones con efectos externos se **simulan** escribiendo en una bandeja de salida, siempre tras la confirmación del usuario.

| Pieza | Archivo | Estado |
|---|---|---|
| Esquemas (traspaso, acción, plan, resultado) | `src/carpinteria/agentes/schemas.py` | ✅ |
| Configuración por agente | `agents.config.yaml` + `configuracion.py` | ✅ |
| Orquestador | `orquestador.py` | ✅ |
| Expediente compartido | `expediente.py` | ✅ |
| Confirmación humana | `confirmacion.py` | ✅ |
| Registro `.md` + `INDEX.md` | `registro.py` | ✅ |
| Enmascarado de datos sensibles | `privacidad.py` | ✅ |
| Agente **Diseño** | `equipo/diseno.py` | ✅ completo |
| Agente **Presupuestos** | `equipo/presupuestos.py` | ✅ completo |
| Producción, Inventario y compras, Administrativo, Marketing | `equipo/esqueletos.py` | 🟡 esqueleto (cálculos simples + TODO) |
| Publicidad | `equipo/esqueletos.py` | ⛔ desactivado por defecto |
| Prompts de sistema | `src/carpinteria/agentes/prompts/*.md` | ✅ (para cuando se conecte un LLM) |
| CLI | `python scripts/agentes.py` | ✅ |
| Vista web de logs | `/agentes/logs` (`web.py`) | ✅ solo en local |

## Flujo entre agentes

```mermaid
flowchart LR
    U([Usuario]) -->|petición| O{{Orquestador}}
    O -->|plan visible| U
    O -.->|confirmación de acciones externas| U

    subgraph a["Flujo a · de medidas a factura"]
        D[Diseño] -->|diseño + supuestos| P[Presupuestos]
        P -->|"requiere aprobación<br/>(aceptación + anticipo)"| PR[Producción]
        PR -->|material necesario| I[Inventario y compras]
        I -->|coste de material| A[Administrativo]
    end

    subgraph b["Flujo b · seguimiento"]
        P2[Presupuestos] -->|sin respuesta ≥ 14 días| M[Marketing]
        M -.->|desactivado| PUB[Publicidad]
    end

    subgraph c["Flujo c · reposición"]
        I2[Inventario] -->|stock bajo| C[(Pedido a proveedor)]
    end

    O --> D
    O --> P2
    O --> I2

    D <-->|modelo 3D| W[/Sección Proyectos de la web/]
    E[(Expediente<br/>JSON + resumen.md)]
    D & P & PR & I & A & M --- E
```

Flujos que el orquestador reconoce (`orquestador.FLUJOS`):

| Flujo | Se activa con | Ruta |
|---|---|---|
| `cotizacion_con_diseno` | Mueble + medidas ("armario de 2,4 m con 3 puertas") | Diseño → Presupuestos |
| `medidas_a_factura` (a) | Lo anterior + "hasta la factura", "flujo completo"… | Diseño → Presupuestos → Producción → Inventario → Administrativo |
| `seguimiento_presupuestos` (b) | "sin respuesta", "seguimiento", "recordatorio"… | Presupuestos → Marketing |
| `reposicion_stock` (c) | "stock bajo", "reponer", "reposición"… | Inventario (→ pedido) |
| `directo` | Palabras clave de un solo agente ("despiece", "facturas", "Instagram"…) | Ese agente |
| `sin_agente` | Nada reconocible | Ninguno: el orquestador pide más datos |

> Simplificación elegida: el enrutado usa reglas y palabras clave, no un LLM, así que es gratis, rápido y testeable. `prompts/orquestador.md` ya está escrito para cambiarlo por un modelo (TODO en `Orquestador.enrutar`).

## Orquestador

1. **Enruta** la petición y **muestra el plan** antes de ejecutar nada (se registra como turno `Orquestador -> Usuario`).
2. Ejecuta los pasos en orden. Cada agente devuelve un `ResultadoAgente` con `escrituras`, `acciones`, `traspasos` e `incidencias`; **el orquestador aplica las escrituras** respetando la propiedad de secciones.
3. **Acciones externas** (`enviar_email`, `hacer_pedido`, `publicar`, `gastar_anuncios`, `emitir_factura`): antes de ejecutarlas pide confirmación mostrando **qué, a quién y con qué datos**. La petición y la respuesta quedan en el log. Sin un «sí» no se ejecuta nada (el confirmador por defecto lo deniega todo).
4. **Traspasos**: si `requiere_aprobacion` es verdadero, pide aprobación (`aprobar_traspaso`); si se deniega, el siguiente paso queda «en espera». Un traspaso a un agente que no está en el plan se anota como pendiente y no se ejecuta solo.
5. **Límites** (`agents.config.yaml → orquestador`): `max_pasos` (12), `max_reintentos` por agente (2) y `max_traspasos_mismo_par` (2, para evitar bucles). Al superarlos, el trabajo se detiene con estado `detenido (...)`.
6. **Agentes desactivados**: nunca reciben trabajo. El paso queda «omitido» y se propone su **alternativa manual** (p. ej. «Despiece a mano con la hoja de cortes del taller»).

Estado final posible: `completado`, `completado con pasos omitidos`, `en espera de aprobación`, `detenido (...)`, `sin completar`.

## Traspaso (handoff)

Definido una sola vez en `schemas.Traspaso`:

```python
class Traspaso(BaseModel):
    trabajo_id: str
    de: str                     # agente que entrega
    para: str                   # agente que recibe
    motivo: str                 # por qué se pasa
    datos: dict                 # lo que el siguiente necesita
    pendientes: list[str]       # lo que falta confirmar
    requiere_aprobacion: bool   # si el usuario debe aprobarlo antes
    creado: datetime
```

## Expediente compartido

Un trabajo = una carpeta en `<AGENTES_DATOS_DIR>/expedientes/<trabajo>/` con `expediente.json` (datos), `resumen.md` (legible y enmascarado) y los archivos que generan los agentes (PDF, plano, ficha). **Cada sección tiene un único dueño**; escribir en una ajena lanza `ConflictoPropiedad` y se registra en el log.

| Sección | Dueño |
|---|---|
| `cliente`, `presupuesto`, `seguimiento` | Presupuestos |
| `diseno`, `modelos_3d` | Diseño |
| `despiece`, `materiales` | Producción |
| `inventario`, `compras` | Inventario y compras |
| `facturas` | Administrativo |
| `marketing` | Marketing |
| `publicidad` | Publicidad |
| `estado` | Orquestador |

Todos pueden **leer** el expediente entero. Cada escritura queda en `historial` con fecha y agente.

## Agentes

La ficha completa de cada uno se obtiene con `python scripts/agentes.py agentes`; también está en su clase (`objetivo`, `entradas`, `salidas`, `herramientas`, `limites`, `ejemplos`, `recibe_de`, `pasa_a`) y en su prompt de `prompts/`.

### Diseño ✅

| | |
|---|---|
| **Objetivo** | Convertir medidas y deseos del cliente en un diseño concreto: medidas completas, componentes, variantes, plano y ficha enlazada a su modelo 3D. |
| **Entradas** | Petición en texto (tipo, medidas, puertas, material); expediente. |
| **Salidas** | Secciones `diseno` y `modelos_3d`; `plano-frontal.svg` y `ficha-producto.md`; traspaso a Presupuestos. |
| **Herramientas** | `interpretar_medidas`, `generar_variantes` (A como lo pidió · B correderas/batientes o madera maciza · C con cajonera), `generar_plano_svg` (alzado + planta acotados), `generar_ficha_producto`, `buscar_modelo_3d` (enlaza `/static/proyectos/<proyecto>/modelo.glb` de la sección **Proyectos** de la web). TODO: generar el modelo con `scripts/blender`. |
| **Límites** | No da precios ni plazos. No inventa medidas: los valores por defecto se anotan como **supuestos a confirmar** y viajan en `pendientes` del traspaso. Respeta `ancho_max_m`/`alto_max_m`; avisa si una puerta mide > 900 mm o < 300 mm. |
| **Ejemplos** | «Armario de 2,4 m con 3 puertas» · «Librero de cedro de 1.8 m de alto por 0.9 m de ancho». |
| **Recibe de / pasa a** | Presupuestos, Marketing / Presupuestos, Producción. |

### Presupuestos ✅

| | |
|---|---|
| **Objetivo** | Convertir un diseño en un presupuesto exacto en PDF, hacer su seguimiento y recordar los pendientes. |
| **Entradas** | Traspaso de Diseño (o el expediente, o la propia petición); datos del cliente; `data/catalogo.json`. |
| **Salidas** | Secciones `cliente`, `presupuesto`, `seguimiento`; `presupuesto-P-AAAA-NNNN.pdf`; acción `enviar_email`; traspaso a Producción (**requiere aprobación**: aceptación + anticipo 50 %); traspaso a Marketing para los que llevan ≥ `dias_pasar_a_marketing` sin respuesta. |
| **Herramientas** | `calcular_precio` (la misma función del asistente actual), `numerar_presupuesto` (contador en `AGENTES_DATOS_DIR`), `generar_pdf` (PDF A4 sin dependencias), `buscar_presupuestos_sin_respuesta`, `enviar_email` (con confirmación). |
| **Límites** | No envía nada sin confirmación. No inventa precios: si el producto no está en el catálogo, pide precio manual. No hace descuentos. |
| **Ejemplos** | «Presupuesta el armario diseñado» · «Cotiza una mesa de roble de 2 m por 1 m» · «¿Qué presupuestos siguen sin respuesta?». |
| **Recibe de / pasa a** | Diseño, Marketing / Producción, Marketing, Diseño. |

### Esqueletos 🟡

| Agente | Objetivo | Hace hoy (simulado) | TODO | Acciones con confirmación |
|---|---|---|---|---|
| **Producción** | Despiece, corte, CNC, lista de materiales | Estima m² desde los componentes de Diseño, tableros con 15 % de merma y herrajes | Despiece real, optimización de corte, DXF | — |
| **Inventario y compras** | Stock, reposiciones, pedidos | Reserva contra el stock del catálogo; detecta stock bajo (< `stock_minimo_m2`) y propone pedido | Stock real, precios de proveedor | `hacer_pedido` (revisión obligatoria si supera `pedido_max_usd`) |
| **Administrativo** | Facturas, cobros, gestoría, impuestos | Prepara la factura del anticipo (50 %) | Cobros, resumen para gestoría, calendario fiscal | `emitir_factura` |
| **Marketing** | Redes, SEO local, reseñas, seguimiento | Redacta el seguimiento de presupuestos sin respuesta | Publicar, SEO, reseñas, informe mensual | `enviar_email`, `publicar` |
| **Publicidad** ⛔ | Google Ads / Meta | Nada: **desactivado** (`activo: false`, `gasto_max_mes_usd: 0`) | Campañas, coste por presupuesto | `gastar_anuncios` |

## Configuración (`agents.config.yaml`)

```yaml
orquestador: { max_pasos: 12, max_reintentos: 2, max_traspasos_mismo_par: 2 }
registro:    { activo: true, nivel: detallado }   # o "resumen" (sin JSON de traspasos)
agentes:
  presupuestos: { activo: true, modelo: ..., limites: { dias_recordatorio: 7, dias_pasar_a_marketing: 14 } }
  publicidad:   { activo: false, limites: { gasto_max_mes_usd: 0 } }
  # ...
```

Variables de entorno (ver `.env.example`; ninguna lleva valores reales):

| Variable | Para qué | Por defecto |
|---|---|---|
| `AGENTES_CONFIG` | Ruta a otro YAML | `agents.config.yaml` |
| `AGENTES_LOGS_DIR` | Carpeta de logs `.md` | `logs/` |
| `AGENTES_DATOS_DIR` | Expedientes, PDFs, contadores y bandeja de salida | `datos_privados/` |
| `AGENTES_LOG_ACTIVO` | Activar/desactivar el registro | `true` |
| `AGENTES_LOG_NIVEL` | `detallado` o `resumen` | `detallado` |
| `AGENTES_LOGS_WEB` | Vista web `/agentes/logs` (solo localhost) | `false` |

## Privacidad

- `logs/`, `datos_privados/` y `bandeja_salida/` están en `.gitignore` y `.dockerignore`: **nada de clientes entra en el repo ni en la imagen**.
- Todo lo que se escribe en logs y en `resumen.md` pasa por `privacidad.enmascarar`, que oculta emails (`a***@***`), teléfonos (`[tel. ***99]`), IBAN (`[IBAN ****1332]`), NIF/NIE/CIF/cédula (`[doc. oculto]`) y claves de API o tokens (`[clave oculta]`). Fechas, importes, medidas y números de presupuesto no se tocan.
- En la consola, al pedir confirmación, el usuario sí ve el destinatario real (necesita saber a quién se envía); en el log queda enmascarado.
- Los logs identifican al cliente por **alias o ID** (`C-014`), no por nombre.

## Cómo usarlo

```bash
# Ver los agentes, su estado y su ficha
python scripts/agentes.py agentes

# Simulación con confirmación por consola (responde s/N a cada acción externa)
python scripts/agentes.py simular "armario de 2,4 m con 3 puertas" --cliente C-014 --email cliente@example.com

# Flujo completo hasta la factura, aprobando todo (útil para demos)
python scripts/agentes.py simular "armario de 2,4 m con 3 puertas, hasta la factura" --aprobar-todo

# Flujo b y c
python scripts/agentes.py simular "¿qué presupuestos siguen sin respuesta?"
python scripts/agentes.py simular "revisa el stock bajo y prepara la reposición"

# Logs
python scripts/agentes.py log lista           # muestra INDEX.md
python scripts/agentes.py log ver T-2026-001  # muestra una conversación
```

Los logs son Markdown normal: se abren con cualquier editor o visor (VS Code: `Ctrl+Shift+V`), empezando por `logs/INDEX.md`, que enlaza cada conversación. Vista web opcional:

```bash
AGENTES_LOGS_WEB=true uvicorn carpinteria.api:app --app-dir src   # luego http://127.0.0.1:8000/agentes/logs
```

Las acciones «ejecutadas» quedan como JSON en `datos_privados/bandeja_salida/<tipo>/`. TODO: conectarlas a SMTP, proveedor, facturación y redes (`acciones.py`).

## Tests

`tests/test_agentes.py` (24 tests) cubre: enrutado de todos los flujos, interpretación de medidas, traspaso Diseño → Presupuestos, confirmación denegada (no se escribe nada en la bandeja de salida y el seguimiento no pasa a «enviado») y aprobada, aprobación del traspaso a Producción, flujo completo hasta la factura, log `.md` con cabecera, `INDEX.md` y datos enmascarados, registro desactivado, enmascarado, propiedad de secciones, agente desactivado, límite de pasos, flujos b y c y la vista web.

```bash
python -m pytest tests/test_agentes.py -v
```

## Ejemplo real: «armario de 2,4 m con 3 puertas»

Log generado por la simulación de entrega (`simular ... --cliente C-014 --email ... --telefono ...`), respondiendo **«s»** a la confirmación de envío. Se reproduce tal cual (el email ya aparece enmascarado). También está en [`docs/ejemplos/2026-11-16_T-2026-001.md`](ejemplos/2026-11-16_T-2026-001.md).

Producción figura como «agente implicado» porque recibe el traspaso, pero no se ejecuta: queda **pendiente** hasta que el cliente acepte y pague el anticipo, que es lo que exige el traspaso con `requiere_aprobacion`.

<details>
<summary>Ver el log completo</summary>

````markdown
# Conversación · T-2026-001

| Campo | Valor |
|---|---|
| Trabajo | T-2026-001 |
| Cliente | C-014 |
| Agentes implicados | Diseño, Presupuestos, Producción |
| Estado final | completado |
| Inicio | 2026-11-16 19:12 |

---

### 19:12 · Usuario -> Orquestador

armario de 2,4 m con 3 puertas

### 19:12 · Orquestador (decisión)

Flujo elegido: cotizacion_con_diseno (Diseño -> Presupuestos).

### 19:12 · Orquestador -> Usuario

**Plan** (flujo: cotizacion_con_diseno), antes de ejecutar:

1. **Diseño**: Interpretar medidas, proponer variantes, plano y ficha con enlace al modelo 3D
2. **Presupuestos**: Calcular el precio con el catálogo, generar el PDF y preparar el envío

### 19:12 · Orquestador -> Diseño

Tarea: armario de 2,4 m con 3 puertas

### 19:12 · Diseño -> Orquestador

Diseño de armario de 2400 × 2000 × 600 mm con 3 puertas; 3 variantes, plano y ficha listos. Supuestos a confirmar: Alto de 2000 mm (estándar, a confirmar); Fondo de 600 mm (estándar, a confirmar); Material sin indicar: se propone melamina/MDF de 18 mm (a confirmar).

> Herramienta: interpretar_medidas -> OK (armario 2400×2000×600 mm, 3 puertas)
> Herramienta: generar_variantes -> OK (3 variantes)
> Herramienta: generar_plano_svg -> OK (plano-frontal.svg)
> Herramienta: generar_ficha_producto -> OK (ficha-producto.md)
> Herramienta: buscar_modelo_3d -> OK (/static/proyectos/armario/modelo.glb)

### 19:12 · Diseño -> Presupuestos (traspaso)

**Motivo:** Diseño listo para presupuestar
**Requiere aprobación:** no
**Pendientes:** Alto de 2000 mm (estándar, a confirmar); Fondo de 600 mm (estándar, a confirmar); Material sin indicar: se propone melamina/MDF de 18 mm (a confirmar)

```json
{
  "tipo": "armario",
  "producto_catalogo": "closet",
  "material": null,
  "ancho_m": 2.4,
  "alto_m": 2.0,
  "fondo_m": 0.6,
  "puertas": 3,
  "correderas": false,
  "variantes": [
    "A · Como lo pidió el cliente",
    "B · Puertas correderas",
    "C · Con cajonera interior"
  ],
  "plano": "plano-frontal.svg",
  "modelo_3d": "/static/proyectos/armario/modelo.glb"
}
```

### 19:12 · Orquestador -> Presupuestos

Tarea: armario de 2,4 m con 3 puertas (viene de Diseño: Diseño listo para presupuestar)

### 19:12 · Presupuestos -> Orquestador

Presupuesto P-2026-0001: Armario a medida de mdf, 2400 × 2000 mm, total 734.0 USD (anticipo 50 %: 367.0), entrega en 20 días. Válido hasta 2026-12-01. PDF: presupuesto-P-2026-0001.pdf.

> Herramienta: calcular_precio -> OK (19.2 m² · 734.0 USD)
> Herramienta: numerar_presupuesto -> OK (P-2026-0001)
> Herramienta: generar_pdf -> OK (presupuesto-P-2026-0001.pdf)

### 19:12 · Orquestador -> Usuario (confirmación pedida)

> Acción: enviar_email (pide Presupuestos)
> Qué se hará: Enviar el presupuesto P-2026-0001 al cliente C-014
> A quién: a***@***
> Con qué datos: {"numero": "P-2026-0001", "asunto": "Presupuesto P-2026-0001 · Carpintería DecoJerry", "adjunto": "presupuesto-P-2026-0001.pdf", "total": "734.0 USD"}

### 19:12 · Usuario -> Orquestador (confirmación)

enviar_email: **Sí**, confirmado.

### 19:12 · Orquestador -> Presupuestos

Acción ejecutada: Enviar el presupuesto P-2026-0001 al cliente C-014

> Herramienta: enviar_email -> OK (SIMULADO: guardado en bandeja_salida/enviar_email/T-2026-001_191215_presupuestos.json)

### 19:12 · Presupuestos -> Producción (traspaso)

**Motivo:** Presupuesto P-2026-0001 listo: fabricar cuando el cliente acepte
**Requiere aprobación:** sí
**Pendientes:** Aceptación del cliente; Anticipo del 50 %

```json
{
  "numero": "P-2026-0001",
  "producto": "closet",
  "material": "mdf",
  "medidas_mm": [
    2400,
    2000,
    600
  ],
  "puertas": 3,
  "total": 734.0
}
```

### 19:12 · Orquestador -> Usuario (resultado final)

- **Diseño**: Diseño de armario de 2400 × 2000 × 600 mm con 3 puertas; 3 variantes, plano y ficha listos. Supuestos a confirmar: Alto de 2000 mm (estándar, a confirmar); Fondo de 600 mm (estándar, a confirmar); Material sin indicar: se propone melamina/MDF de 18 mm (a confirmar).
- **Presupuestos**: Presupuesto P-2026-0001: Armario a medida de mdf, 2400 × 2000 mm, total 734.0 USD (anticipo 50 %: 367.0), entrega en 20 días. Válido hasta 2026-12-01. PDF: presupuesto-P-2026-0001.pdf.

**Pendiente:**
- Producción: Presupuesto P-2026-0001 listo: fabricar cuando el cliente acepte (siguiente fase, fuera de este plan)

Expediente: `resumen.md` del trabajo T-2026-001.
````

</details>
