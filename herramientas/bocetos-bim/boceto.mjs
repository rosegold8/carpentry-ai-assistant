// Boceto frontal de un mueble a partir de sus medidas.
//
//   node boceto.mjs ejemplos/librero.json [--out salidas]
//   node boceto.mjs ejemplos/cocina-corredizas.piezas.json   (piezas sacadas de un .blend con desde_blend.py)
//
// Escribe dos archivos con el mismo dibujo:
//   <slug>.excalidraw  JSON abierto de Excalidraw (array `elements`): se abre y se edita
//                      en https://excalidraw.com, en la extensión de VS Code o en el visor local.
//   <slug>.svg         el mismo boceto dibujado con rough.js (trazo a mano), listo para la web.
//
// Las semillas (seed) son fijas: el mismo JSON de entrada da siempre el mismo dibujo.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import rough from "roughjs";

const ESCALA = 3; // píxeles por centímetro
const ORIGEN = { x: 80, y: 90 };
const TINTA = "#3b2a1a"; // marrón oscuro del logo
const MADERA = "#e9d8bd";
const FUENTE_SVG = "Virgil, 'Segoe Print', 'Comic Sans MS', cursive";

/** Valida y completa la ficha del mueble: medidas en cm, o una lista de `piezas` en metros. */
export function leerMueble(datos) {
  if (Array.isArray(datos.piezas)) return leerPiezas(datos);
  const m = { repisas: 0, grosor: 1.8, ...datos };
  for (const campo of ["ancho", "alto", "fondo", "grosor"]) {
    if (!(typeof m[campo] === "number" && m[campo] > 0)) {
      throw new Error(`"${campo}" debe ser un número mayor que 0 (cm)`);
    }
  }
  if (!Number.isInteger(m.repisas) || m.repisas < 0) throw new Error('"repisas" debe ser un entero >= 0');
  if (m.alto - 2 * m.grosor <= m.repisas * m.grosor) throw new Error("no caben tantas repisas en ese alto");
  m.slug ??= "mueble";
  m.nombre ??= m.slug;
  return m;
}

/** Ficha con piezas 3D (malla en metros, de desde_blend.py): calcula la caja de cada pieza en cm. */
function leerPiezas(datos) {
  if (!datos.piezas.length) throw new Error('"piezas" está vacía');
  const cajas = datos.piezas.map((p) => {
    const v = p.malla?.vertices;
    if (!Array.isArray(v) || !v.length) throw new Error(`la pieza "${p.nombre}" no tiene vértices`);
    const min = [0, 1, 2].map((i) => Math.min(...v.map((q) => q[i])) * 100);
    const max = [0, 1, 2].map((i) => Math.max(...v.map((q) => q[i])) * 100);
    return { nombre: p.nombre, grupo: p.grupo ?? "", material: p.material ?? "", color: p.color ?? MADERA, min, max };
  });
  const ext = (i, f) => f(...cajas.map((c) => (f === Math.min ? c.min[i] : c.max[i])));
  const r = (x) => Math.round(x * 10) / 10;
  return {
    modo: "piezas", slug: datos.slug ?? "mueble", nombre: datos.nombre ?? datos.slug ?? "mueble",
    material: datos.material, cajas,
    ancho: r(ext(0, Math.max) - ext(0, Math.min)), fondo: r(ext(1, Math.max) - ext(1, Math.min)),
    alto: r(ext(2, Math.max) - ext(2, Math.min)), z0: ext(2, Math.min), x0: ext(0, Math.min),
  };
}

/** Piezas del mueble en vista frontal, en cm, con el origen arriba a la izquierda. */
export function piezas(m) {
  const g = m.grosor;
  const lista = [
    { nombre: "lateral izquierdo", x: 0, y: 0, w: g, h: m.alto },
    { nombre: "lateral derecho", x: m.ancho - g, y: 0, w: g, h: m.alto },
    { nombre: "techo", x: g, y: 0, w: m.ancho - 2 * g, h: g },
    { nombre: "base", x: g, y: m.alto - g, w: m.ancho - 2 * g, h: g },
  ];
  const hueco = (m.alto - 2 * g - m.repisas * g) / (m.repisas + 1);
  for (let i = 0; i < m.repisas; i++) {
    lista.push({ nombre: `repisa ${i + 1}`, x: g, y: g + hueco * (i + 1) + g * i, w: m.ancho - 2 * g, h: g });
  }
  return lista;
}

// ---------- Excalidraw ----------

function base(tipo, id, seed, x, y, w, h) {
  return {
    id, type: tipo, x, y, width: w, height: h, angle: 0,
    strokeColor: TINTA, backgroundColor: "transparent", fillStyle: "hachure",
    strokeWidth: 2, strokeStyle: "solid", roughness: 1, opacity: 100,
    groupIds: [], frameId: null, roundness: null, seed,
    version: 1, versionNonce: seed * 7 + 1, isDeleted: false,
    boundElements: null, updated: 1, link: null, locked: false,
  };
}

function texto(id, seed, x, y, cadena, tam = 20, alinear = "left") {
  const ancho = Math.round(cadena.length * tam * 0.55);
  return {
    ...base("text", id, seed, alinear === "center" ? x - ancho / 2 : x, y, ancho, Math.round(tam * 1.25)),
    text: cadena, originalText: cadena, fontSize: tam, fontFamily: 1,
    textAlign: alinear, verticalAlign: "top", containerId: null, autoResize: true, lineHeight: 1.25,
  };
}

function flecha(id, seed, x1, y1, x2, y2) {
  return {
    ...base("arrow", id, seed, x1, y1, Math.abs(x2 - x1), Math.abs(y2 - y1)),
    strokeWidth: 1, points: [[0, 0], [x2 - x1, y2 - y1]], lastCommittedPoint: null,
    startBinding: null, endBinding: null, startArrowhead: "arrow", endArrowhead: "arrow", elbowed: false,
  };
}

/** Rectángulos de la vista frontal de un mueble hecho de piezas 3D, de atrás hacia delante. */
function rectangulosDePiezas(m) {
  const S = ESCALA, { x: X, y: Y } = ORIGEN;
  // En Blender el frente mira a -y: se dibuja primero lo de más atrás (y mayor).
  const orden = [...m.cajas].sort((a, b) => b.min[1] + b.max[1] - (a.min[1] + a.max[1]));
  return orden.map((c, i) => {
    const w = c.max[0] - c.min[0], h = c.max[2] - c.min[2];
    const x = c.min[0] - m.x0, y = m.alto - (c.max[2] - m.z0);
    const fina = Math.min(w, h) < 3;
    return {
      ...base("rectangle", `pieza-${i + 1}`, 2000 + i, X + x * S, Y + y * S, w * S, h * S),
      backgroundColor: c.color, fillStyle: "solid", strokeWidth: fina ? 1 : 1.5, roughness: fina ? 0.5 : 1,
      customData: { pieza: c.nombre, grupo: c.grupo, material: c.material, cm: { x, y, ancho: w, alto: h } },
    };
  });
}

/** Elementos de Excalidraw (en píxeles) para el boceto frontal con cotas. */
export function elementosExcalidraw(m) {
  const S = ESCALA, { x: X, y: Y } = ORIGEN;
  let seed = 1000;
  const els = [];
  if (m.modo === "piezas") {
    els.push(...rectangulosDePiezas(m));
  } else {
    for (const p of piezas(m)) {
      seed++;
      els.push({
        ...base("rectangle", `pieza-${els.length + 1}`, seed, X + p.x * S, Y + p.y * S, p.w * S, p.h * S),
        backgroundColor: MADERA, customData: { pieza: p.nombre, cm: { x: p.x, y: p.y, ancho: p.w, alto: p.h } },
      });
    }
  }
  const W = m.ancho * S, H = m.alto * S;
  els.push(flecha("cota-ancho", ++seed, X, Y + H + 30, X + W, Y + H + 30));
  els.push(texto("cota-ancho-txt", ++seed, X + W / 2, Y + H + 40, `${m.ancho} cm`, 20, "center"));
  els.push(flecha("cota-alto", ++seed, X - 30, Y, X - 30, Y + H));
  els.push(texto("cota-alto-txt", ++seed, X - 75, Y + H / 2 - 12, `${m.alto} cm`, 20, "left"));
  els[els.length - 1].angle = -Math.PI / 2;
  els.push(texto("titulo", ++seed, X, Y - 70, m.nombre, 28));
  const nota = (m.modo === "piezas"
    ? [`fondo ${m.fondo} cm`, `${m.cajas.length} piezas`, m.material]
    : [`fondo ${m.fondo} cm`, `tablero ${m.grosor} cm`, m.material]).filter(Boolean).join(" · ");
  els.push(texto("nota", ++seed, X, Y - 36, nota, 16));
  return els;
}

export function archivoExcalidraw(m) {
  return {
    type: "excalidraw",
    version: 2,
    source: "https://github.com/rosegold8/carpentry-ai-assistant",
    elements: elementosExcalidraw(m),
    appState: { gridSize: null, viewBackgroundColor: "#ffffff" },
    files: {},
  };
}

// ---------- SVG con rough.js ----------

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function caminos(gen, dibujable) {
  return gen.toPaths(dibujable).map((p) =>
    `<path d="${p.d}" stroke="${p.stroke}" stroke-width="${p.strokeWidth}" fill="${p.fill ?? "none"}"/>`);
}

/** Dibuja con rough.js los elementos de Excalidraw (rectángulos, flechas y textos). */
export function svgDesdeElementos(elementos) {
  const gen = rough.generator();
  const partes = [];
  let maxX = 0, maxY = 0;
  for (const e of elementos) {
    maxX = Math.max(maxX, e.x + e.width);
    maxY = Math.max(maxY, e.y + e.height);
    const op = { seed: e.seed, roughness: e.roughness, stroke: e.strokeColor, strokeWidth: e.strokeWidth };
    if (e.type === "rectangle") {
      const fill = e.backgroundColor !== "transparent" ? { fill: e.backgroundColor, fillStyle: e.fillStyle, fillWeight: 1, hachureGap: 6 } : {};
      partes.push(...caminos(gen, gen.rectangle(e.x, e.y, e.width, e.height, { ...op, ...fill })));
    } else if (e.type === "arrow") {
      const [[ax, ay], [bx, by]] = e.points.map(([px, py]) => [e.x + px, e.y + py]);
      partes.push(...caminos(gen, gen.line(ax, ay, bx, by, op)));
      const ang = Math.atan2(by - ay, bx - ax), L = 12, A = 0.45;
      for (const [px, py, a] of [[ax, ay, ang], [bx, by, ang + Math.PI]]) {
        for (const s of [-1, 1]) {
          partes.push(...caminos(gen, gen.line(px, py, px + L * Math.cos(a + s * A), py + L * Math.sin(a + s * A), op)));
        }
      }
    } else if (e.type === "text") {
      const cx = e.x + e.width / 2, cy = e.y + e.height / 2;
      const centrado = e.textAlign === "center" || e.angle;
      const giro = e.angle ? ` transform="rotate(${(e.angle * 180) / Math.PI} ${cx} ${cy})"` : "";
      partes.push(`<text x="${centrado ? cx : e.x}" y="${e.y + e.fontSize}" text-anchor="${centrado ? "middle" : "start"}" ` +
        `font-family="${FUENTE_SVG}" font-size="${e.fontSize}" fill="${e.strokeColor}"${giro}>${esc(e.text)}</text>`);
    }
  }
  const w = Math.ceil(maxX + 60), h = Math.ceil(maxY + 40);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">\n` +
    `<rect width="100%" height="100%" fill="#ffffff"/>\n${partes.join("\n")}\n</svg>\n`;
}

// ---------- CLI ----------

if (resolve(process.argv[1] ?? "") === fileURLToPath(import.meta.url)) {
  const entrada = process.argv[2];
  if (!entrada) {
    console.error("Uso: node boceto.mjs <mueble.json> [--out <carpeta>]");
    process.exit(1);
  }
  const i = process.argv.indexOf("--out");
  const salida = i > 0 ? process.argv[i + 1] : join(dirname(fileURLToPath(import.meta.url)), "salidas");
  const m = leerMueble(JSON.parse(readFileSync(entrada, "utf8")));
  mkdirSync(salida, { recursive: true });
  const exc = archivoExcalidraw(m);
  const rutaExc = join(salida, `${m.slug}.excalidraw`);
  const rutaSvg = join(salida, `${m.slug}.svg`);
  writeFileSync(rutaExc, JSON.stringify(exc, null, 2) + "\n");
  writeFileSync(rutaSvg, svgDesdeElementos(exc.elements));
  console.log(`BOCETO ${m.slug}: ${exc.elements.length} elementos -> ${basename(rutaExc)}, ${basename(rutaSvg)}`);
}
