// Visor/editor local de archivos .excalidraw con el paquete oficial @excalidraw/excalidraw.
// Se compila con `npm run visor:build` y se sirve con `npm run visor` (http://localhost:5180).
// Abre ?archivo=<url> (por defecto el boceto de ejemplo) o un archivo elegido en la barra.
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Excalidraw, exportToSvg, loadFromBlob } from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";

window.EXCALIDRAW_ASSET_PATH = "https://unpkg.com/@excalidraw/excalidraw@0.18.1/dist/prod/";
const estado = (t) => { document.getElementById("estado").textContent = t; };

function Visor() {
  const [api, setApi] = useState(null);

  async function cargar(blob, nombre) {
    const escena = await loadFromBlob(blob, null, null);
    api.updateScene({ elements: escena.elements, appState: { ...escena.appState, viewBackgroundColor: "#ffffff" } });
    api.scrollToContent(escena.elements, { fitToContent: true });
    window.__elementos = escena.elements.length;
    estado(`${nombre}: ${escena.elements.length} elementos`);
  }

  useEffect(() => {
    if (!api) return;
    const url = new URLSearchParams(location.search).get("archivo") || "ejemplo.excalidraw";
    fetch(url).then((r) => (r.ok ? r.blob() : Promise.reject(new Error(r.status))))
      .then((b) => cargar(b, url))
      .catch((e) => estado(`No se pudo abrir ${url} (${e.message})`));
    document.getElementById("archivo").onchange = (ev) => {
      const f = ev.target.files[0];
      if (f) cargar(f, f.name);
    };
    document.getElementById("exportar").onclick = async () => {
      const svg = await exportToSvg({ elements: api.getSceneElements(), appState: api.getAppState(), files: api.getFiles() });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([svg.outerHTML], { type: "image/svg+xml" }));
      a.download = "boceto.svg";
      a.click();
    };
    window.__exportarSvg = async () =>
      (await exportToSvg({ elements: api.getSceneElements(), appState: api.getAppState(), files: api.getFiles() })).outerHTML;
  }, [api]);

  return <Excalidraw excalidrawAPI={setApi} langCode="es-ES" />;
}

createRoot(document.getElementById("app")).render(<Visor />);
