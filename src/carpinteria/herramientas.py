"""Herramientas (tools) que el modelo puede llamar por sí mismo.

Cada herramienta es una función normal de Python. Además definimos su
"esquema" en JSON para que el modelo sepa qué hace y qué parámetros recibe.
El modelo NO ejecuta el código: solo pide que lo ejecutemos nosotros y
nos pasa los argumentos. Así los cálculos de precios son exactos y no
dependen de que el modelo "adivine" números.
"""

from sqlalchemy.exc import SQLAlchemyError

from .catalogo import cargar_catalogo


class ErrorHerramienta(ValueError):
    """Error controlado que se le devuelve al modelo para que corrija su petición."""


def _buscar(seccion: str, nombre: str) -> dict:
    """Busca un material o producto en el catálogo sin importar mayúsculas."""
    datos = cargar_catalogo()[seccion]
    clave = nombre.strip().lower()
    if clave not in datos:
        opciones = ", ".join(sorted(datos))
        raise ErrorHerramienta(f"'{nombre}' no existe en {seccion}. Opciones válidas: {opciones}.")
    return datos[clave]


def calcular_precio(producto: str, material: str, largo_m: float, ancho_m: float, cantidad: int = 1) -> dict:
    """Calcula el precio de un mueble a medida.

    Fórmula: área (largo x ancho) x precio del material por m2 x factor del
    producto (cuánta madera extra lleva: patas, repisas, puertas...) + mano de obra.
    """
    if largo_m <= 0 or ancho_m <= 0:
        raise ErrorHerramienta("Las medidas deben ser mayores que cero.")
    if cantidad < 1:
        raise ErrorHerramienta("La cantidad debe ser al menos 1.")

    info_producto = _buscar("productos", producto)
    info_material = _buscar("materiales", material)

    area_m2 = largo_m * ancho_m
    madera_m2 = round(area_m2 * info_producto["factor_material"], 2)
    costo_material = round(madera_m2 * info_material["precio_m2"], 2)
    precio_unitario = round(costo_material + info_producto["mano_de_obra"], 2)

    return {
        "producto": producto.lower(),
        "material": material.lower(),
        "medidas": f"{largo_m} m x {ancho_m} m",
        "cantidad": cantidad,
        "madera_necesaria_m2": madera_m2,
        "costo_material": costo_material,
        "mano_de_obra": info_producto["mano_de_obra"],
        "precio_unitario": precio_unitario,
        "total": round(precio_unitario * cantidad, 2),
        "moneda": cargar_catalogo()["negocio"]["moneda"],
        "dias_entrega": info_producto["dias_entrega"],
    }


def consultar_stock(material: str) -> dict:
    """Indica cuántos m2 de un material hay en el taller."""
    info = _buscar("materiales", material)
    return {
        "material": material.lower(),
        "stock_m2": info["stock_m2"],
        "disponible": info["stock_m2"] > 0,
    }


def search_knowledge_base(query: str, k: int | None = None) -> dict:
    """Busca en la base de conocimiento del taller (RAG) los fragmentos más relevantes.

    Devuelve texto con su fuente, nunca precios: los importes que haya en los
    documentos se ocultan y las cotizaciones siguen saliendo de calcular_precio.
    """
    if not isinstance(query, str) or len(query.strip()) < 3:
        raise ErrorHerramienta("La consulta debe ser un texto de al menos 3 caracteres.")
    if k is not None and (isinstance(k, bool) or not isinstance(k, int)):
        raise ErrorHerramienta("k debe ser un número entero.")
    # Import perezoso: numpy y la base de datos solo se cargan si el modelo usa esta herramienta.
    from .rag import busqueda

    return busqueda.consultar(query, k)


def _con_cotizador(funcion, **argumentos) -> dict:
    """Ejecuta una estimación del cotizador (BD aparte, solo lectura). Import perezoso."""
    from .cotizador import db as db_cotizador
    from .cotizador import estimador

    if not db_cotizador.configurado():
        raise ErrorHerramienta("El cotizador no está disponible; usa calcular_precio con el catálogo.")
    try:
        with db_cotizador.motor().connect() as conn:
            return getattr(estimador, funcion)(conn, **argumentos)
    except estimador.SinPlantilla as error:
        return {"a_medida": True, "mensaje": str(error)}


def estimar_mueble(tipo: str, ancho_cm: float, alto_cm: float, fondo_cm: float | None = None,
                   madera: str | None = None, cantidad: int = 1) -> dict:
    """Presupuesto estimado (rango) de un mueble según las plantillas y precios del taller."""
    return _con_cotizador("estimar_mueble", tipo=tipo, ancho_cm=ancho_cm, alto_cm=alto_cm,
                          fondo_cm=fondo_cm, madera=madera, cantidad=cantidad)


def estimar_materiales(tipo: str, ancho_cm: float, alto_cm: float, fondo_cm: float | None = None,
                       madera: str | None = None, acabado: str | None = None, manos: int = 2) -> dict:
    """Cantidad aproximada de madera (tableros), pintura/barniz y demás materiales de un mueble."""
    return _con_cotizador("estimar_materiales", tipo=tipo, ancho_cm=ancho_cm, alto_cm=alto_cm,
                          fondo_cm=fondo_cm, madera=madera, acabado=acabado, manos=manos)


# Esquemas de las herramientas. Más abajo se envuelven en el formato `tools`
# de la API de OpenAI, que entienden Groq, Gemini, OpenRouter, Ollama, etc.
_ESQUEMAS = [
    {
        "name": "calcular_precio",
        "description": (
            "Calcula el precio exacto de un mueble a medida según producto, material y medidas. "
            "Úsala siempre que el cliente pida una cotización; nunca calcules precios de memoria."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "producto": {"type": "string", "description": "Tipo de mueble, por ejemplo: mesa, silla, librero, closet, cama, puerta."},
                "material": {"type": "string", "description": "Madera a usar: pino, cedro, roble, nogal o mdf."},
                "largo_m": {"type": "number", "description": "Largo en metros."},
                "ancho_m": {"type": "number", "description": "Ancho (o alto, en puertas y libreros) en metros."},
                "cantidad": {"type": "integer", "description": "Número de piezas iguales. Por defecto 1."},
            },
            "required": ["producto", "material", "largo_m", "ancho_m"],
        },
    },
    {
        "name": "consultar_stock",
        "description": "Consulta cuántos metros cuadrados de un material hay disponibles en el taller.",
        "parameters": {
            "type": "object",
            "properties": {
                "material": {"type": "string", "description": "Madera a consultar: pino, cedro, roble, nogal o mdf."},
            },
            "required": ["material"],
        },
    },
    {
        "name": "search_knowledge_base",
        "description": (
            "Busca en la base de conocimiento de la carpintería: tipos de madera, acabados y barnices, "
            "plazos y proceso de pedido, garantía y devoluciones, formas de pago, cuidado y mantenimiento "
            "de muebles y preguntas frecuentes. Úsala cuando el catálogo no baste para responder. "
            "No sirve para precios: para eso está calcular_precio."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Lo que se quiere saber, en español y con palabras clave. Ejemplo: 'cuidado de una mesa de roble barnizada'."},
                "k": {"type": "integer", "description": "Número de fragmentos a recuperar (1 a 8). Por defecto 4."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "estimar_mueble",
        "description": (
            "Presupuesto ESTIMADO (rango mínimo-máximo) de un mueble a partir de sus medidas, usando las plantillas "
            "y precios reales del taller. Úsala cuando el cliente describa un armario, estantería, mesa, puerta, "
            "cocina o cajonera con medidas. Si devuelve a_medida=true, dile que requiere visita y no inventes precio."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tipo": {"type": "string", "description": "armario, mesa, estanteria, cocina, puerta o cajonera."},
                "ancho_cm": {"type": "number", "description": "Ancho en centímetros."},
                "alto_cm": {"type": "number", "description": "Alto en centímetros."},
                "fondo_cm": {"type": "number", "description": "Fondo/profundidad en cm (opcional)."},
                "madera": {"type": "string", "description": "Material pedido, p. ej. pino, mdf, melamina (opcional)."},
                "cantidad": {"type": "integer", "description": "Número de piezas iguales. Por defecto 1."},
            },
            "required": ["tipo", "ancho_cm", "alto_cm"],
        },
    },
    {
        "name": "estimar_materiales",
        "description": (
            "Estima cuánta madera (tableros enteros), pintura o barniz y otros materiales hacen falta para un "
            "mueble. Úsala con clientes que dan detalles (tipo de madera, medidas) o preguntan por materiales."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tipo": {"type": "string", "description": "armario, mesa, estanteria, cocina, puerta o cajonera."},
                "ancho_cm": {"type": "number", "description": "Ancho en centímetros."},
                "alto_cm": {"type": "number", "description": "Alto en centímetros."},
                "fondo_cm": {"type": "number", "description": "Fondo en cm (opcional)."},
                "madera": {"type": "string", "description": "Material pedido, p. ej. pino, mdf (opcional)."},
                "acabado": {"type": "string", "description": "barniz o pintura, si lo quiere (opcional)."},
                "manos": {"type": "integer", "description": "Manos de acabado. Por defecto 2."},
            },
            "required": ["tipo", "ancho_cm", "alto_cm"],
        },
    },
]

HERRAMIENTAS = [{"type": "function", "function": esquema} for esquema in _ESQUEMAS]

# Relaciona el nombre que usa el modelo con la función de Python real.
_FUNCIONES = {
    "calcular_precio": calcular_precio,
    "consultar_stock": consultar_stock,
    "search_knowledge_base": search_knowledge_base,
    "estimar_mueble": estimar_mueble,
    "estimar_materiales": estimar_materiales,
}


def ejecutar_herramienta(nombre: str, argumentos: dict) -> dict:
    """Ejecuta la herramienta que pidió el modelo y devuelve su resultado.

    Si algo falla (material inexistente, medidas inválidas...) devolvemos el
    error como dato, para que el modelo pueda explicárselo al cliente.
    """
    funcion = _FUNCIONES.get(nombre)
    if funcion is None:
        return {"error": f"Herramienta desconocida: {nombre}"}
    try:
        return funcion(**argumentos)
    except (ErrorHerramienta, TypeError) as error:
        return {"error": str(error)}
    except SQLAlchemyError:
        return {"error": "El cotizador no está disponible ahora mismo; usa calcular_precio con el catálogo."}
