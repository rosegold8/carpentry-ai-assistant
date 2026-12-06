"""Modelo 3D/BIM de un mueble a partir de sus medidas (mismo JSON que boceto.mjs).

    python modelo_bim.py ejemplos/librero.json [--out salidas]
    python modelo_bim.py ejemplos/cocina-corredizas.piezas.json   (piezas de un .blend, ver desde_blend.py)

Escribe tres archivos:
  <slug>.city.json  CityJSON 2.0: el mueble como BuildingFurniture (una caja sólida por pieza).
  <slug>.ifc        IFC4 (STEP) con un IfcFurniture, hecho con IfcOpenShell. Se abre en
                    Blender + Bonsai, FreeCAD, BIMvision o cualquier visor IFC.
  <slug>.ifc.json   el mismo IFC4 en ifcJSON (formato JSON de buildingSMART, versión 0.0.1).

Medidas de entrada en cm; los modelos salen en metros. Ejes: x = ancho, y = fondo, z = alto.
"""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.material
import ifcopenshell.api.project
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.style
import ifcopenshell.api.unit
import ifcopenshell.guid
from ifcopenshell.util.shape_builder import ShapeBuilder

AQUI = Path(__file__).resolve().parent
SISTEMA = "DecoJerry bocetos-bim (rosegold8/carpentry-ai-assistant)"


# ---------- Mueble y piezas (misma lógica que boceto.mjs) ----------


def leer_mueble(datos: dict) -> dict:
    if isinstance(datos.get("piezas"), list):
        return leer_piezas(datos)
    m = {"repisas": 0, "grosor": 1.8, **datos}
    for campo in ("ancho", "alto", "fondo", "grosor"):
        if not (isinstance(m[campo], (int, float)) and m[campo] > 0):
            raise ValueError(f'"{campo}" debe ser un número mayor que 0 (cm)')
    if not isinstance(m["repisas"], int) or m["repisas"] < 0:
        raise ValueError('"repisas" debe ser un entero >= 0')
    if m["alto"] - 2 * m["grosor"] <= m["repisas"] * m["grosor"]:
        raise ValueError("no caben tantas repisas en ese alto")
    m.setdefault("slug", "mueble")
    m.setdefault("nombre", m["slug"])
    return m


def leer_piezas(datos: dict) -> dict:
    """Ficha con piezas 3D de desde_blend.py: mallas trianguladas en metros."""
    if not datos["piezas"]:
        raise ValueError('"piezas" está vacía')
    for p in datos["piezas"]:
        malla = p.get("malla") or {}
        if not malla.get("vertices") or not malla.get("caras"):
            raise ValueError(f'la pieza "{p.get("nombre")}" no tiene malla')
        if any(len(c) != 3 for c in malla["caras"]):
            raise ValueError(f'la pieza "{p.get("nombre")}" no está triangulada')
    m = {"modo": "piezas", **datos}
    m.setdefault("slug", "mueble")
    m.setdefault("nombre", m["slug"])
    todos = [v for p in m["piezas"] for v in p["malla"]["vertices"]]
    m["ancho"], m["fondo"], m["alto"] = (
        round((max(v[i] for v in todos) - min(v[i] for v in todos)) * 100, 1) for i in range(3))
    return m


def grupos(m: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for p in m["piezas"]:
        out.setdefault(p.get("grupo") or p["nombre"], []).append(p)
    return out


def _rgb(hexa: str) -> tuple[float, float, float]:
    h = (hexa or "#c8b49a").lstrip("#")
    return tuple(round(int(h[i:i + 2], 16) / 255, 4) for i in (0, 2, 4))


def piezas(m: dict) -> list[dict]:
    """Piezas en vista frontal (cm, origen arriba a la izquierda), igual que boceto.mjs."""
    g = m["grosor"]
    lista = [
        {"nombre": "lateral izquierdo", "x": 0, "y": 0, "w": g, "h": m["alto"]},
        {"nombre": "lateral derecho", "x": m["ancho"] - g, "y": 0, "w": g, "h": m["alto"]},
        {"nombre": "techo", "x": g, "y": 0, "w": m["ancho"] - 2 * g, "h": g},
        {"nombre": "base", "x": g, "y": m["alto"] - g, "w": m["ancho"] - 2 * g, "h": g},
    ]
    hueco = (m["alto"] - 2 * g - m["repisas"] * g) / (m["repisas"] + 1)
    for i in range(m["repisas"]):
        lista.append({"nombre": f"repisa {i + 1}", "x": g, "y": g + hueco * (i + 1) + g * i,
                      "w": m["ancho"] - 2 * g, "h": g})
    return lista


def cajas(m: dict) -> list[dict]:
    """Cada pieza como caja 3D en metros: origen (x, y, z) y tamaño (dx, dy, dz)."""
    out = []
    for p in piezas(m):
        z = m["alto"] - (p["y"] + p["h"])
        out.append({"nombre": p["nombre"], "origen": (p["x"] / 100, 0.0, z / 100),
                    "tam": (p["w"] / 100, m["fondo"] / 100, p["h"] / 100)})
    return out


# ---------- CityJSON 2.0 ----------

# Caras de una caja (índices de sus 8 vértices), orientadas hacia fuera.
CARAS = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]


def _slug_id(texto: str) -> str:
    return texto.lower().replace("_", "-").replace(" ", "-")


def cityjson_piezas(m: dict) -> dict:
    """Un BuildingFurniture por grupo (MultiSurface de triángulos) con el color de cada material."""
    escala = 0.001
    indice: dict[tuple[int, int, int], int] = {}
    materiales: dict[str, int] = {}
    apariencia = []
    hijos = {}
    for grupo, lista in grupos(m).items():
        superficies, valores = [], []
        for p in lista:
            mat = p.get("material") or "sin material"
            if mat not in materiales:
                materiales[mat] = len(apariencia)
                apariencia.append({"name": mat, "diffuseColor": list(_rgb(p.get("color")))})
            ids = [indice.setdefault(tuple(round(c / escala) for c in v), len(indice))
                   for v in p["malla"]["vertices"]]
            for a, b, c in p["malla"]["caras"]:
                tri = [ids[a], ids[b], ids[c]]
                if len(set(tri)) == 3:  # sin triángulos degenerados al redondear a mm
                    superficies.append([tri])
                    valores.append(materiales[mat])
        hijos[f"{m['slug']}-{_slug_id(grupo)}"] = {
            "type": "BuildingFurniture",
            "parents": ["espacio-cliente"],
            "attributes": {"grupo": grupo, "piezas": [p["nombre"] for p in lista]},
            "geometry": [{"type": "MultiSurface", "lod": "2", "boundaries": superficies,
                          "material": {"visual": {"values": valores}}}],
        }
    return {
        "type": "CityJSON",
        "version": "2.0",
        "transform": {"scale": [escala] * 3, "translate": [0.0, 0.0, 0.0]},
        "metadata": {"title": f"{m['nombre']} · DecoJerry", "referenceDate": "2026-12-06"},
        "CityObjects": {
            "espacio-cliente": {
                "type": "Building",
                "attributes": {"descripcion": "Espacio del cliente donde va el mueble", "mueble": m["nombre"],
                               "ancho_cm": m["ancho"], "alto_cm": m["alto"], "fondo_cm": m["fondo"]},
                "children": list(hijos),
            },
            **hijos,
        },
        "appearance": {"materials": apariencia},
        "vertices": [list(v) for v in indice],
    }


def cityjson(m: dict) -> dict:
    if m.get("modo") == "piezas":
        return cityjson_piezas(m)
    escala = 0.001  # vértices enteros en mm
    indice: dict[tuple[int, int, int], int] = {}  # vértices compartidos entre piezas, sin duplicar
    solidos = []
    for c in cajas(m):
        (x, y, z), (dx, dy, dz) = c["origen"], c["tam"]
        ids = []
        for vz in (z, z + dz):
            for vx, vy in ((x, y), (x + dx, y), (x + dx, y + dy), (x, y + dy)):
                v = (round(vx / escala), round(vy / escala), round(vz / escala))
                ids.append(indice.setdefault(v, len(indice)))
        solidos.append([[[[ids[i] for i in cara]] for cara in CARAS]])
    vertices = [list(v) for v in indice]
    slug = m["slug"]
    return {
        "type": "CityJSON",
        "version": "2.0",
        "transform": {"scale": [escala, escala, escala], "translate": [0.0, 0.0, 0.0]},
        "metadata": {"title": f"{m['nombre']} · DecoJerry", "referenceDate": "2026-12-06"},
        "CityObjects": {
            "espacio-cliente": {
                "type": "Building",
                "attributes": {"descripcion": "Espacio del cliente donde va el mueble"},
                "children": [slug],
            },
            slug: {
                "type": "BuildingFurniture",
                "parents": ["espacio-cliente"],
                "attributes": {
                    "nombre": m["nombre"],
                    "material": m.get("material", ""),
                    "ancho_cm": m["ancho"], "alto_cm": m["alto"], "fondo_cm": m["fondo"],
                    "piezas": [c["nombre"] for c in cajas(m)],
                },
                "geometry": [{"type": "MultiSolid", "lod": "2", "boundaries": solidos}],
            },
        },
        "vertices": vertices,
    }


# ---------- IFC4 con IfcOpenShell ----------


def ifc(m: dict) -> ifcopenshell.file:
    f = ifcopenshell.api.project.create_file(version="IFC4")
    proyecto = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="DecoJerry")
    unidades = [ifcopenshell.api.unit.add_si_unit(f, unit_type=t)
                for t in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "PLANEANGLEUNIT")]  # metro, m², m³, radián
    ifcopenshell.api.unit.assign_unit(f, units=unidades)
    modelo = ifcopenshell.api.context.add_context(f, context_type="Model")
    cuerpo = ifcopenshell.api.context.add_context(
        f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=modelo)

    sitio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Taller")
    edificio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name="Espacio del cliente")
    planta = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="Planta")
    ifcopenshell.api.aggregate.assign_object(f, relating_object=proyecto, products=[sitio])
    ifcopenshell.api.aggregate.assign_object(f, relating_object=sitio, products=[edificio])
    ifcopenshell.api.aggregate.assign_object(f, relating_object=edificio, products=[planta])

    if m.get("modo") == "piezas":
        _ifc_piezas(f, m, planta, cuerpo)
        _guids_estables(f, m)
        return f

    mueble = ifcopenshell.api.root.create_entity(f, ifc_class="IfcFurniture", name=m["nombre"])
    mueble.Description = m.get("material") or None
    ifcopenshell.api.geometry.edit_object_placement(f, product=mueble)
    ifcopenshell.api.spatial.assign_container(f, relating_structure=planta, products=[mueble])

    sb = ShapeBuilder(f)
    items = []
    for c in cajas(m):
        (x, y, z), (dx, dy, dz) = c["origen"], c["tam"]
        perfil = sb.rectangle(size=(dx, dy))
        items.append(sb.extrude(perfil, magnitude=dz, position=(x, y, z)))
    rep = sb.get_representation(cuerpo, items)
    ifcopenshell.api.geometry.assign_representation(f, product=mueble, representation=rep)
    _guids_estables(f, m)
    return f


def _guids_estables(f: ifcopenshell.file, m: dict) -> None:
    """GlobalId derivados del slug: regenerar el mismo mueble da el mismo archivo."""
    for i, e in enumerate(f.by_type("IfcRoot")):
        e.GlobalId = ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, f"decojerry/{m['slug']}/{i}").hex)


def _ifc_piezas(f: ifcopenshell.file, m: dict, planta, cuerpo) -> None:
    """Un IfcFurniture por grupo; cada pieza es un IfcTriangulatedFaceSet con el color de su material."""
    estilos, materiales = {}, {}
    for p in m["piezas"]:
        nombre = p.get("material") or "sin material"
        if nombre in estilos:
            continue
        estilo = ifcopenshell.api.style.add_style(f, name=nombre)
        r, g, b = _rgb(p.get("color"))
        ifcopenshell.api.style.add_surface_style(
            f, style=estilo, ifc_class="IfcSurfaceStyleShading",
            attributes={"SurfaceColour": {"Name": None, "Red": r, "Green": g, "Blue": b}})
        material = ifcopenshell.api.material.add_material(f, name=nombre, category="wood")
        ifcopenshell.api.style.assign_material_style(f, material=material, style=estilo, context=cuerpo)
        estilos[nombre], materiales[nombre] = estilo, material

    sb = ShapeBuilder(f)
    muebles = []
    for grupo, lista in grupos(m).items():
        mueble = ifcopenshell.api.root.create_entity(f, ifc_class="IfcFurniture", name=grupo.replace("_", " "))
        mueble.Description = m["nombre"]
        ifcopenshell.api.geometry.edit_object_placement(f, product=mueble)
        items = []
        for p in lista:
            puntos = f.createIfcCartesianPointList3D([tuple(float(c) for c in v) for v in p["malla"]["vertices"]])
            caras = [tuple(i + 1 for i in c) for c in p["malla"]["caras"]]
            item = f.createIfcTriangulatedFaceSet(puntos, None, None, caras, None)
            ifcopenshell.api.style.assign_item_style(f, item=item, style=estilos[p.get("material") or "sin material"])
            items.append(item)
        rep = sb.get_representation(cuerpo, items, "Tessellation")
        ifcopenshell.api.geometry.assign_representation(f, product=mueble, representation=rep)
        usados = list(dict.fromkeys(p.get("material") or "sin material" for p in lista))
        if len(usados) == 1:
            ifcopenshell.api.material.assign_material(f, products=[mueble], material=materiales[usados[0]])
        else:
            conjunto = ifcopenshell.api.material.add_material_set(
                f, name=grupo, set_type="IfcMaterialConstituentSet")
            for u in usados:
                ifcopenshell.api.material.add_constituent(f, constituent_set=conjunto, material=materiales[u])
            ifcopenshell.api.material.assign_material(f, products=[mueble], material=conjunto)
        muebles.append(mueble)
    ifcopenshell.api.spatial.assign_container(f, relating_structure=planta, products=muebles)


# ---------- IFC -> ifcJSON ----------


def _clave(nombre: str) -> str:
    return nombre[0].lower() + nombre[1:]


def _tipo(e: ifcopenshell.entity_instance) -> str:
    t = e.is_a()
    return t[3:] if t.startswith("Ifc") else t


def _uuid(guid: str) -> str:
    return str(uuid.UUID(ifcopenshell.guid.expand(guid)))


def _valor(v):
    if isinstance(v, ifcopenshell.entity_instance):
        if v.id() == 0:  # tipo definido (p. ej. IfcLabel) en un SELECT
            return {"type": _tipo(v), "value": _valor(v.wrappedValue)}
        if hasattr(v, "GlobalId"):
            return {"type": _tipo(v), "ref": _uuid(v.GlobalId)}
        return _entidad(v)
    if isinstance(v, (tuple, list)):
        return [_valor(x) for x in v]
    return v


def _entidad(e: ifcopenshell.entity_instance) -> dict:
    out = {"type": _tipo(e)}
    for k, v in e.get_info(recursive=False, include_identifier=False).items():
        if k == "type" or v is None:
            continue
        out[_clave(k)] = _uuid(v) if k == "GlobalId" else _valor(v)
    return out


def ifc_a_ifcjson(f: ifcopenshell.file) -> dict:
    """ifcJSON 0.0.1: las entidades con GlobalId van en `data` y se citan con `ref`;
    el resto (geometría, ubicaciones, unidades) va anidado dentro de quien las usa."""
    return {
        "type": "ifcJSON",
        "version": "0.0.1",
        "schemaIdentifier": f.schema,
        "originatingSystem": SISTEMA,
        "preprocessorVersion": f"IfcOpenShell {ifcopenshell.version}",
        "timeStamp": "2026-12-06T00:00:00",
        "data": [_entidad(e) for e in f.by_type("IfcRoot")],
    }


# ---------- CLI ----------


def generar(entrada: Path, salida: Path) -> dict[str, Path]:
    m = leer_mueble(json.loads(entrada.read_text(encoding="utf-8")))
    salida.mkdir(parents=True, exist_ok=True)
    rutas = {
        "cityjson": salida / f"{m['slug']}.city.json",
        "ifc": salida / f"{m['slug']}.ifc",
        "ifcjson": salida / f"{m['slug']}.ifc.json",
    }
    sangria = None if m.get("modo") == "piezas" else 1  # mallas grandes: JSON compacto
    rutas["cityjson"].write_text(json.dumps(cityjson(m), ensure_ascii=False, indent=sangria) + "\n", encoding="utf-8")
    modelo = ifc(m)
    modelo.write(str(rutas["ifc"]))
    rutas["ifcjson"].write_text(json.dumps(ifc_a_ifcjson(modelo), ensure_ascii=False, indent=sangria) + "\n",
                                encoding="utf-8")
    return rutas


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mueble", type=Path, help="JSON con nombre, slug, ancho, alto, fondo, grosor, repisas (cm)")
    ap.add_argument("--out", type=Path, default=AQUI / "salidas")
    a = ap.parse_args()
    rutas = generar(a.mueble, a.out)
    print("MODELO " + ", ".join(p.name for p in rutas.values()))


if __name__ == "__main__":
    main()
