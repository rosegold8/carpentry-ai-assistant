"""Extrae las piezas de un .blend a un JSON de piezas que entienden boceto.mjs y modelo_bim.py.

    python desde_blend.py proyecto.blend [--out ejemplos/<slug>.piezas.json] [--nombre "..."] [--excluir Piso]

Necesita el módulo bpy (pip install bpy, en un entorno aparte con la misma versión de Python
que pide bpy) o ejecutarlo dentro de Blender:

    blender -b proyecto.blend --python desde_blend.py -- proyecto.blend

Cada malla visible se guarda triangulada, en metros y en coordenadas del mundo, con su
material y color. El grupo es el nombre del objeto sin el sufijo numérico
(Frente_003 -> Frente). El conjunto se traslada para que la esquina mínima quede en (0, 0, 0).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import bpy  # noqa: I001  (bpy antes que bmesh: bmesh vive dentro de bpy)
import bmesh


def color_material(mat) -> str:
    if mat is None:
        return "#c8b49a"
    rgba = list(mat.diffuse_color)
    if mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                rgba = list(n.inputs["Base Color"].default_value)
                break

    def srgb(c: float) -> int:  # lineal -> sRGB
        c = max(0.0, min(1.0, c))
        c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return round(c * 255)

    return "#" + "".join(f"{srgb(c):02x}" for c in rgba[:3])


def extraer(ruta: Path, nombre: str | None, excluir: list[str]) -> dict:
    bpy.ops.wm.open_mainfile(filepath=str(ruta))
    escala = bpy.context.scene.unit_settings.scale_length or 1.0
    dg = bpy.context.evaluated_depsgraph_get()
    piezas = []
    for o in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if o.type != "MESH" or o.hide_get() or o.hide_render:
            continue
        grupo = re.sub(r"[_.]\d+$", "", o.name)
        if grupo in excluir or o.name in excluir:
            continue
        ev = o.evaluated_get(dg)
        bm = bmesh.new()
        bm.from_mesh(ev.to_mesh())
        ev.to_mesh_clear()
        bm.transform(o.matrix_world)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        verts = [[round(c * escala, 5) for c in v.co] for v in bm.verts]
        caras = [[v.index for v in f.verts] for f in bm.faces]
        bm.free()
        mat = o.active_material
        piezas.append({
            "nombre": o.name, "grupo": grupo,
            "material": mat.name if mat else "", "color": color_material(mat),
            "malla": {"vertices": verts, "caras": caras},
        })
    if not piezas:
        raise SystemExit("El .blend no tiene mallas visibles")
    minimo = [min(v[i] for p in piezas for v in p["malla"]["vertices"]) for i in range(3)]
    for p in piezas:
        p["malla"]["vertices"] = [[round(v[i] - minimo[i], 5) for i in range(3)] for v in p["malla"]["vertices"]]
    slug = re.sub(r"_final$|_v\d+$", "", ruta.stem)
    return {
        "nombre": nombre or slug.replace("-", " ").capitalize(),
        "slug": slug,
        "unidades": "m",
        "ejes": "x = ancho, y = fondo (negativo hacia el frente, como en Blender), z = alto",
        "origen": ruta.name,
        "piezas": piezas,
    }


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blend", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--nombre")
    ap.add_argument("--slug")
    ap.add_argument("--excluir", nargs="*", default=["Piso"], help="grupos u objetos que no son del mueble")
    a = ap.parse_args(argv)
    datos = extraer(a.blend.resolve(), a.nombre, a.excluir)
    if a.slug:
        datos["slug"] = a.slug
    out = a.out or Path(__file__).resolve().parent / "ejemplos" / f"{datos['slug']}.piezas.json"
    out.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    n = sum(len(p["malla"]["caras"]) for p in datos["piezas"])
    print(f"PIEZAS {datos['slug']}: {len(datos['piezas'])} piezas, {n} triángulos -> {out.name}")


if __name__ == "__main__":
    main()
