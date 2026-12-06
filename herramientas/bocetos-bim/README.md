# Bocetos y modelos BIM de los muebles

Herramientas locales para dibujar un mueble a partir de sus medidas y sacarlo en cuatro formatos abiertos. No forman parte de la web ni de la imagen Docker.

| Formato | Para qué sirve | Herramienta instalada |
|---|---|---|
| `.excalidraw` | Boceto editable (JSON con un array `elements`). Se abre en [excalidraw.com](https://excalidraw.com), en la extensión *Excalidraw* de VS Code o en el visor local. | `@excalidraw/excalidraw` 0.18.1 (npm) |
| `.svg` | El mismo boceto con trazo a mano, listo para la web o el PDF del portafolio. | `roughjs` 4.6.6 (npm) |
| `.city.json` | CityJSON 2.0: el mueble como `BuildingFurniture`, una caja sólida por pieza. | `cjio` 0.10.1 (pip) y `cjval` (validador) |
| `.ifc` / `.ifc.json` | IFC4 con un `IfcFurniture`, y el mismo modelo en ifcJSON 0.0.1. | `ifcopenshell` 0.9.0 (pip) |

Todo sale de un JSON con las medidas en centímetros (ejemplo: [`ejemplos/librero.json`](ejemplos/librero.json)):

```json
{ "nombre": "Librero de 4 repisas", "slug": "librero", "material": "Pino laqueado blanco",
  "ancho": 90, "alto": 180, "fondo": 30, "grosor": 1.8, "repisas": 4 }
```

Los resultados del ejemplo están en [`salidas/`](salidas/).

### Desde un modelo de Blender

Si el mueble ya está modelado, `desde_blend.py` saca sus piezas (mallas en metros, con material y color) a un JSON de piezas que los otros dos scripts entienden. Ejemplo: la cocina con puertas corredizas (`cocina-corredizas_final.blend`, 68 piezas, 3,46 × 0,64 × 2,22 m):

```powershell
# Necesita bpy: pip install bpy (en su propio entorno) o ejecutarlo dentro de Blender
python desde_blend.py D:uta\cocina-corredizas_final.blend --nombre "Cocina con puertas corredizas"
#   o: blender -b --python desde_blend.py -- D:uta\cocina-corredizas_final.blend

node boceto.mjs ejemplos\cocina-corredizas.piezas.json
python modelo_bim.py ejemplos\cocina-corredizas.piezas.json
```

El grupo de cada pieza es el nombre del objeto sin el número (`Frente_003` → `Frente`). En CityJSON cada grupo es un `BuildingFurniture` con los colores de sus materiales, y en IFC es un `IfcFurniture` con sus materiales y colores. El suelo (`Piso`) se excluye; con `--excluir` puedes quitar otros grupos.

## 1. Instalar (una vez)

Requisitos: Node 20 o superior y Python 3.11 o superior. En Windows, desde PowerShell:

```powershell
cd D:\ProyectosRS\carpentry-ai-assistant\herramientas\bocetos-bim
npm install
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Opcional, para validar CityJSON con el validador oficial (necesita [Rust](https://rustup.rs)):

```powershell
cargo install cjval --features build-binary
```

## 2. Usar

```powershell
# Boceto: salidas\librero.excalidraw y salidas\librero.svg
node boceto.mjs ejemplos\librero.json

# Modelo 3D/BIM: salidas\librero.city.json, librero.ifc y librero.ifc.json
python modelo_bim.py ejemplos\librero.json
```

Para un mueble nuevo, copia `ejemplos\librero.json`, cambia las medidas y el `slug`, y ejecuta los dos comandos. Con `--out <carpeta>` se guardan en otra carpeta (por ejemplo `04_exports` del proyecto en el portafolio).

## 3. Ver y comprobar los resultados

- **Excalidraw (visor local)**: `npm run visor` y abre <http://localhost:5180>. Carga el ejemplo; con *Abrir .excalidraw* eliges otro archivo, lo editas y *Descargar SVG* lo exporta con el motor oficial de Excalidraw. También puedes arrastrar el `.excalidraw` a excalidraw.com.
- **CityJSON**: `cjio salidas\librero.city.json info` muestra el tipo y la caja (0,90 × 0,30 × 1,80 m). `cjval salidas\librero.city.json` lo valida contra el esquema oficial. Sin Rust, súbelo a <https://validator.cityjson.org>. Se ve en 3D en <https://ninja.cityjson.org>.
- **IFC**: `python -m ifcopenshell.validate salidas\librero.ifc`. Se abre en Blender con el complemento **Bonsai**, en FreeCAD o en BIMvision.
- **Pruebas automáticas**: `npm test` (boceto y rough.js) y `python -m pytest tests` (CityJSON, IFC, ifcJSON y que boceto y modelo usen las mismas piezas).

## Decisiones

- **Excalidraw**: el archivo `.excalidraw` se escribe directamente (es JSON abierto). El paquete npm `@excalidraw/excalidraw` es un componente de React para el navegador, por eso se usa en el visor local (compilado con esbuild) y no en el script de Node.
- **rough.js**: es el mismo motor de trazo que usa Excalidraw. El SVG se dibuja con las mismas semillas que el `.excalidraw`, así que sale igual cada vez.
- **CityJSON**: el mueble va como `BuildingFurniture` dentro de un `Building` llamado "espacio del cliente", porque CityJSON exige que el mobiliario tenga un edificio padre. Vértices en milímetros enteros (`transform.scale` = 0,001).
- **ifcJSON**: no hay una librería mantenida en pip, así que `modelo_bim.py` crea el IFC4 con IfcOpenShell y lo convierte a ifcJSON 0.0.1 siguiendo el formato de buildingSMART: las entidades con `GlobalId` van en `data` y se citan con `ref`, el resto va anidado. Los `GlobalId` se derivan del `slug`, así que regenerar el mismo mueble da el mismo archivo.
- **Figuras del portafolio** (`build_figura.mjs`): siguen igual. Usan el kit *anatomy* instalado en el PC, que no está en el repo. Estas herramientas son independientes: el boceto es la vista frontal acotada y el modelo BIM sirve para Blender (Bonsai) y para clientes o arquitectos que trabajan con IFC.
