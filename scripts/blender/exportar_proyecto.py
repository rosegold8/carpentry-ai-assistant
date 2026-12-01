"""Exporta un proyecto de Blender a la web: modelo GLB (Draco) + dos renders WebP.

Se ejecuta con Blender sin interfaz (ver docs/blender-export.md):

    blender -b proyecto.blend --python scripts/blender/exportar_proyecto.py -- <slug>
    blender -b --python scripts/blender/exportar_proyecto.py -- <slug> --placeholder

Genera en src/carpinteria/web/static/proyectos/<slug>/:
    modelo.glb    modelo para el visor 3D (compresión Draco)
    render.webp   render con materiales (póster del visor y lado "realidad")
    plano.webp    render de líneas (lado "plano" del comparador)
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / "src" / "carpinteria" / "web" / "static" / "proyectos"
ANCHO, ALTO = 1600, 1200


def argumentos():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args:
        raise SystemExit("Uso: blender -b [archivo.blend] --python exportar_proyecto.py -- <slug> [--placeholder]")
    return args[0], "--placeholder" in args


def mallas():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def caja_envolvente():
    puntos = [o.matrix_world @ Vector(v) for o in mallas() for v in o.bound_box]
    minimo = Vector(min(p[i] for p in puntos) for i in range(3))
    maximo = Vector(max(p[i] for p in puntos) for i in range(3))
    return minimo, maximo


def material(nombre, color, rugosidad=0.6):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rugosidad
    return mat


def tabla(nombre, centro, medidas, mat):
    bpy.ops.mesh.primitive_cube_add(location=centro)
    obj = bpy.context.object
    obj.name = nombre
    obj.scale = (medidas[0] / 2, medidas[1] / 2, medidas[2] / 2)
    obj.data.materials.append(mat)
    return obj


def construir_placeholder():
    """Librero de ejemplo (0,90 x 0,30 x 1,80 m, tablero de 18 mm). Sustituir por el modelo real."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ancho, fondo, alto, g = 0.90, 0.30, 1.80, 0.018
    madera = material("Tablero", (0.55, 0.36, 0.2))
    trasera = material("Trasera", (0.4, 0.26, 0.15))
    for signo, lado in ((-1, "izquierdo"), (1, "derecho")):
        tabla(f"Lateral {lado}", (signo * (ancho - g) / 2, 0, alto / 2), (g, fondo, alto), madera)
    repisas = 6
    for i in range(repisas):
        z = g / 2 + i * (alto - g) / (repisas - 1)
        tabla(f"Repisa {i + 1}", (0, 0, z), (ancho - 2 * g, fondo, g), madera)
    tabla("Trasera", (0, fondo / 2 - 0.003, alto / 2), (ancho, 0.006, alto), trasera)


def asegurar_camara_y_luz():
    escena = bpy.context.scene
    minimo, maximo = caja_envolvente()
    centro, radio = (minimo + maximo) / 2, (maximo - minimo).length / 2
    if escena.camera is None:
        cam = bpy.data.objects.new("Camara", bpy.data.cameras.new("Camara"))
        escena.collection.objects.link(cam)
        direccion = Vector((1, -1.25, 0.6)).normalized()
        cam.data.lens = 50
        distancia = radio / math.tan(cam.data.angle_y / 2) * 1.15
        cam.location = centro + direccion * distancia
        cam.rotation_euler = (centro - cam.location).to_track_quat("-Z", "Y").to_euler()
        escena.camera = cam
    if not any(o.type == "LIGHT" for o in escena.objects):
        sol = bpy.data.objects.new("Sol", bpy.data.lights.new("Sol", "SUN"))
        sol.data.energy = 3
        sol.rotation_euler = (math.radians(50), 0, math.radians(35))
        escena.collection.objects.link(sol)
    if escena.world is None:
        escena.world = bpy.data.worlds.new("Mundo")
        escena.world.color = (0.25, 0.25, 0.25)


def render(ruta, motor):
    escena = bpy.context.scene
    r = escena.render
    r.engine = motor
    r.resolution_x, r.resolution_y, r.resolution_percentage = ANCHO, ALTO, 100
    r.film_transparent = True
    r.image_settings.file_format = "WEBP"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.quality = 82
    r.filepath = str(ruta)
    if motor == "BLENDER_WORKBENCH":
        s = escena.display.shading
        s.light = "FLAT"
        s.color_type = "SINGLE"
        s.single_color = (0.03, 0.03, 0.028)
        s.show_object_outline = True
        s.object_outline_color = (0.93, 0.92, 0.89)
        s.show_cavity = True
        s.cavity_type = "BOTH"
        s.cavity_ridge_factor = 2.5
        s.cavity_valley_factor = 2.5
        s.curvature_ridge_factor = 2.0
        s.curvature_valley_factor = 2.0
        escena.display.render_aa = "16"
    bpy.ops.render.render(write_still=True)


def exportar_glb(ruta):
    bpy.ops.export_scene.gltf(
        filepath=str(ruta),
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_image_format="WEBP",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )


def main():
    slug, placeholder = argumentos()
    if placeholder:
        construir_placeholder()
    if not mallas():
        raise SystemExit("La escena no tiene mallas que exportar.")
    bpy.context.scene.frame_set(bpy.context.scene.frame_start)
    destino = SALIDA / slug
    destino.mkdir(parents=True, exist_ok=True)

    exportar_glb(destino / "modelo.glb")
    asegurar_camara_y_luz()
    motor_original = bpy.context.scene.render.engine
    eevee = motor_original if motor_original.startswith("BLENDER_EEVEE") else "BLENDER_EEVEE"
    render(destino / "render.webp", eevee)
    render(destino / "plano.webp", "BLENDER_WORKBENCH")

    minimo, maximo = caja_envolvente()
    medidas = maximo - minimo
    peso = (destino / "modelo.glb").stat().st_size / 1024
    print(f"EXPORTADO {slug}: {peso:.0f} KB · ancho {medidas.x:.2f} m · fondo {medidas.y:.2f} m · alto {medidas.z:.2f} m")


main()
