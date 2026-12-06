// node --test tests/   (desde herramientas/bocetos-bim)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { archivoExcalidraw, leerMueble, piezas, svgDesdeElementos } from "../boceto.mjs";

const librero = leerMueble(JSON.parse(readFileSync(new URL("../ejemplos/librero.json", import.meta.url), "utf8")));

test("el .excalidraw tiene la estructura del formato abierto", () => {
  const a = archivoExcalidraw(librero);
  assert.equal(a.type, "excalidraw");
  assert.equal(a.version, 2);
  assert.ok(Array.isArray(a.elements));
  const ids = new Set(a.elements.map((e) => e.id));
  assert.equal(ids.size, a.elements.length, "ids únicos");
  for (const e of a.elements) {
    for (const k of ["id", "type", "x", "y", "width", "height", "seed", "version", "isDeleted"]) assert.ok(k in e, `${e.id} sin ${k}`);
  }
  // 4 piezas de caja + 4 repisas, 2 cotas con flecha
  assert.equal(a.elements.filter((e) => e.type === "rectangle").length, 8);
  assert.equal(a.elements.filter((e) => e.type === "arrow").length, 2);
});

test("las repisas reparten el hueco por igual", () => {
  const reps = piezas(librero).filter((p) => p.nombre.startsWith("repisa"));
  const huecos = reps.map((p, i) => p.y - (i ? reps[i - 1].y + p.h : librero.grosor));
  for (const h of huecos) assert.ok(Math.abs(h - huecos[0]) < 1e-9);
});

test("rough.js dibuja el SVG y es reproducible", () => {
  const els = archivoExcalidraw(librero).elements;
  const svg = svgDesdeElementos(els);
  assert.match(svg, /^<svg /);
  assert.ok((svg.match(/<path /g) ?? []).length > 20);
  assert.equal(svg, svgDesdeElementos(els), "mismas semillas, mismo dibujo");
});

test("medidas imposibles dan error claro", () => {
  assert.throws(() => leerMueble({ ancho: 0, alto: 10, fondo: 10 }), /ancho/);
  assert.throws(() => leerMueble({ ancho: 50, alto: 10, fondo: 10, repisas: 9 }), /repisas/);
});

test("piezas de un .blend: un rectángulo por pieza y cotas del conjunto", () => {
  const datos = JSON.parse(readFileSync(new URL("../ejemplos/cocina-corredizas.piezas.json", import.meta.url), "utf8"));
  const m = leerMueble(datos);
  assert.equal(m.modo, "piezas");
  assert.deepEqual([m.ancho, m.alto], [346, 222]);
  const els = archivoExcalidraw(m).elements;
  assert.equal(els.filter((e) => e.type === "rectangle").length, datos.piezas.length);
  assert.ok(els.some((e) => e.type === "text" && e.text === "346 cm"));
  assert.throws(() => leerMueble({ piezas: [] }), /vacía/);
});
