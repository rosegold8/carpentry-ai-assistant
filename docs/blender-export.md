# Exportar proyectos de Blender a la web

La sección **Proyectos** de la web muestra cada mueble con `<model-viewer>`. Cada proyecto vive en `src/carpinteria/web/static/proyectos/<slug>/`:

| Archivo | Uso | Objetivo |
|---|---|---|
| `modelo.glb` | Visor 3D (carga diferida) | Draco, **< 5 MB** (ideal < 2 MB) |
| `render.webp` | Póster del visor y alternativa si no hay WebGL | 1600 × 1200, transparente |
| `plano.webp` | Vista de líneas | 1600 × 1200, transparente |

El agente **Diseño** enlaza `modelo.glb` en la ficha de producto cuando el proyecto existe (ver `docs/agentes.md`).

## Exportación automática (recomendada)

```bash
# Desde la raíz del repo, con el .blend del proyecto
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b ruta\al\proyecto.blend --python scripts/blender/exportar_proyecto.py -- armario

# Modelo de ejemplo (librero 0,90 × 0,30 × 1,80 m) para probar el visor sin un .blend
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b --python scripts/blender/exportar_proyecto.py -- librero --placeholder
```

El script exporta el GLB con Draco (nivel 6, texturas en WebP, sin cámaras, luces ni animaciones), añade cámara y luz si la escena no tiene, hace los dos renders e imprime el peso y las medidas finales:

```
EXPORTADO armario: 640 KB · ancho 2.40 m · fondo 0.60 m · alto 2.00 m
```

**Revisa esas medidas**: deben ser las reales del mueble en metros. Si salen 240 m o 0,024 m, la escena tiene mal la escala (siguiente apartado).

## Preparar el .blend

1. **Unidades**: *Scene Properties → Units* → Metric, *Unit Scale* = 1.0, *Length* = Meters. Si el modelo se hizo en centímetros con escala 0.01, selecciona todo → `S` → `0.01` → `Ctrl+A` → *All Transforms*.
2. **Aplica transformaciones** (`Ctrl+A` → *All Transforms*) a todas las piezas: el visor usa la escala real.
3. **Borra lo que no se ve**: suelos de cientos de metros, planos auxiliares, colecciones ocultas, cámaras de referencia. El encuadre del visor y de los renders se calcula con la caja que envuelve **todas** las mallas.
4. **Origen**: el mueble apoyado en el suelo (Z = 0) y centrado en X/Y.
5. **Materiales**: Principled BSDF. Texturas de 1024 px como máximo (2048 solo si se ven de cerca).
6. **Polígonos**: < 100 000 triángulos por mueble. Usa *Decimate* en tiradores o molduras muy densas.

## Exportación manual (sin el script)

*File → Export → glTF 2.0*:

- Format: **glTF Binary (.glb)**
- Include: *Selected Objects* si hay restos en la escena; sin cámaras ni luces
- Transform: **+Y Up**
- Data → Mesh: *Apply Modifiers* ✔
- Data → Material → Images: **WebP**
- Data → Compression: ✔ **Draco**, nivel 6, *Position* 14, *Normal* 10, *Tex Coord* 12
- Animation: desactivado

Guarda como `src/carpinteria/web/static/proyectos/<slug>/modelo.glb` y haz los renders (*Render → Render Image → Save As*, WebP, RGBA, fondo transparente en *Film → Transparent*).

## Comprobar

1. Peso: `modelo.glb` < 5 MB.
2. Abre <https://modelviewer.dev/editor/> y arrastra el GLB: debe verse entero, con su escala y sin piezas flotando.
3. En local (`uvicorn carpinteria.api:app --app-dir src`) abre la sección Proyectos y revisa la consola del navegador. Si cambias un GLB ya publicado, añade `?v=N` a su `src` para saltar la caché.

## Problemas conocidos de los .blend actuales

- `cocina-isla.blend`: un único cubo de ~90 m, así que el render sale casi vacío. Hay que escalarlo o rehacerlo con las medidas reales.
- `armario.blend`: está en centímetros y tiene un suelo de ~800 m que agranda el encuadre. Hay que borrar el suelo y pasarlo a metros.
