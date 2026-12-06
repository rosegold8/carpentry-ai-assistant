"""python -m pytest herramientas/bocetos-bim/tests  (necesita requirements.txt de esta carpeta)"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ifcopenshell = pytest.importorskip("ifcopenshell")
import ifcopenshell.geom  # noqa: E402

AQUI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AQUI))
import modelo_bim  # noqa: E402

EJEMPLO = AQUI / "ejemplos" / "librero.json"


@pytest.fixture(scope="module")
def salidas(tmp_path_factory):
    return modelo_bim.generar(EJEMPLO, tmp_path_factory.mktemp("salidas"))


def test_cityjson_medidas_y_tipo(salidas):
    cj = json.loads(salidas["cityjson"].read_text(encoding="utf-8"))
    assert cj["type"] == "CityJSON" and cj["version"] == "2.0"
    mueble = cj["CityObjects"]["librero"]
    assert mueble["type"] == "BuildingFurniture"
    assert len(mueble["geometry"][0]["boundaries"]) == 8  # una caja por pieza
    esc = cj["transform"]["scale"][0]
    maximos = [max(v[i] for v in cj["vertices"]) * esc for i in range(3)]
    assert maximos == pytest.approx([0.9, 0.3, 1.8])
    assert len({tuple(v) for v in cj["vertices"]}) == len(cj["vertices"]), "sin vértices duplicados"


@pytest.mark.skipif(not shutil.which("cjval"), reason="cjval no instalado (cargo install cjval --features build-binary)")
def test_cityjson_valido_con_cjval(salidas):
    r = subprocess.run(["cjval", "-r", str(salidas["cityjson"])], capture_output=True, text=True, check=True)
    informe = json.loads(r.stdout)
    assert informe["valid"] and not informe["has_warnings"]


def test_ifc_abre_y_mide_lo_correcto(salidas):
    f = ifcopenshell.open(str(salidas["ifc"]))
    (mueble,) = f.by_type("IfcFurniture")
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    v = ifcopenshell.geom.create_shape(s, mueble).geometry.verts
    xs, ys, zs = v[0::3], v[1::3], v[2::3]
    assert (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) == pytest.approx((0.9, 0.3, 1.8))


def test_ifcjson_refs_resueltas_y_estable(salidas, tmp_path):
    d = json.loads(salidas["ifcjson"].read_text(encoding="utf-8"))
    assert d["type"] == "ifcJSON" and d["schemaIdentifier"] == "IFC4"
    ids = {o["globalId"] for o in d["data"]}
    refs = []

    def recorrer(o):
        if isinstance(o, dict):
            if "ref" in o:
                refs.append(o["ref"])
            for x in o.values():
                recorrer(x)
        elif isinstance(o, list):
            for x in o:
                recorrer(x)

    recorrer(d["data"])
    assert refs and set(refs) <= ids
    otra = modelo_bim.generar(EJEMPLO, tmp_path)
    assert otra["ifcjson"].read_text(encoding="utf-8") == salidas["ifcjson"].read_text(encoding="utf-8")


def test_boceto_y_modelo_usan_las_mismas_piezas():
    exc = json.loads((AQUI / "salidas" / "librero.excalidraw").read_text(encoding="utf-8"))
    del_boceto = [e["customData"]["cm"] for e in exc["elements"] if e.get("customData")]
    m = modelo_bim.leer_mueble(json.loads(EJEMPLO.read_text(encoding="utf-8")))
    del_modelo = [{"x": p["x"], "y": p["y"], "ancho": p["w"], "alto": p["h"]} for p in modelo_bim.piezas(m)]
    assert len(del_boceto) == len(del_modelo)
    for a, b in zip(del_boceto, del_modelo):
        assert a == pytest.approx(b)


COCINA = AQUI / "ejemplos" / "cocina-corredizas.piezas.json"


@pytest.fixture(scope="module")
def cocina(tmp_path_factory):
    return modelo_bim.generar(COCINA, tmp_path_factory.mktemp("cocina"))


def test_piezas_cityjson_un_mueble_por_grupo(cocina):
    datos = json.loads(COCINA.read_text(encoding="utf-8"))
    cj = json.loads(cocina["cityjson"].read_text(encoding="utf-8"))
    muebles = [o for o in cj["CityObjects"].values() if o["type"] == "BuildingFurniture"]
    assert len(muebles) == len({p["grupo"] for p in datos["piezas"]})
    assert {m["name"] for m in cj["appearance"]["materials"]} == {p["material"] for p in datos["piezas"]}
    esc = cj["transform"]["scale"][0]
    assert [max(v[i] for v in cj["vertices"]) * esc for i in range(3)] == pytest.approx([3.46, 0.636, 2.22], abs=0.002)


@pytest.mark.skipif(not shutil.which("cjval"), reason="cjval no instalado")
def test_piezas_cityjson_valido(cocina):
    r = subprocess.run(["cjval", "-r", str(cocina["cityjson"])], capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["valid"]


def test_piezas_ifc_geometria_y_materiales(cocina):
    f = ifcopenshell.open(str(cocina["ifc"]))
    muebles = f.by_type("IfcFurniture")
    assert len(muebles) == 7
    assert {m.Name for m in f.by_type("IfcMaterial")} == {"Base_y_piso", "Estructura", "Frentes_claros", "Acento_madera"}
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    xs, zs = [], []
    for m in muebles:
        v = ifcopenshell.geom.create_shape(s, m).geometry.verts
        xs += v[0::3]
        zs += v[2::3]
    assert (max(xs) - min(xs), max(zs) - min(zs)) == pytest.approx((3.46, 2.22), abs=0.002)
