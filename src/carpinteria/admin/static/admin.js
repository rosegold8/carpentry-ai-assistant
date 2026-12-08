// Panel /admin: pequeños comportamientos sin scripts en línea (la CSP los bloquea).
document.addEventListener("submit", (evento) => {
  const mensaje = evento.target.dataset.confirmar;
  if (mensaje && !window.confirm(mensaje)) evento.preventDefault();
});

document.querySelectorAll("select[data-autoenviar]").forEach((select) => {
  select.addEventListener("change", () => select.form.requestSubmit());
});

document.querySelectorAll("[data-menu]").forEach((boton) => {
  boton.addEventListener("click", () => {
    const lateral = boton.closest(".lateral");
    const abierto = lateral.classList.toggle("abierto");
    boton.setAttribute("aria-expanded", String(abierto));
  });
});

// Chat cotizador del inicio (solo admin). Todo el texto se pinta con textContent: nada de HTML del modelo.
document.querySelectorAll("form[data-cotizador]").forEach((form) => {
  const log = form.parentElement.querySelector("[data-chat-log]");
  const boton = form.querySelector("button[type=submit]");
  const campo = form.elements.mensaje;
  let historial = [];

  const burbuja = (clase, texto) => {
    const p = document.createElement("p");
    p.className = `burbuja ${clase}`;
    p.textContent = texto;
    log.appendChild(p);
    log.scrollTop = log.scrollHeight;
    return p;
  };

  form.querySelector("[data-chat-reiniciar]").addEventListener("click", () => {
    historial = [];
    log.replaceChildren();
    campo.focus();
  });

  campo.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey) {
      evento.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const mensaje = campo.value.trim();
    if (mensaje.length < 3) return;
    const datos = new FormData(form);
    datos.set("mensaje", mensaje);
    datos.set("historial", JSON.stringify(historial));
    burbuja("usuario", mensaje);
    campo.value = "";
    boton.disabled = true;
    const espera = burbuja("asistente pensando", "Calculando…");
    try {
      const r = await fetch(form.action, { method: "POST", body: datos, credentials: "same-origin" });
      const json = await r.json().catch(() => ({}));
      espera.remove();
      if (!r.ok) {
        burbuja("error", json.detail || "No se pudo calcular. Inténtalo de nuevo.");
        return;
      }
      const p = burbuja("asistente", json.respuesta);
      if (json.total > 0) {
        const total = document.createElement("span");
        total.className = "chat-total";
        total.textContent = `Total calculado: ${json.total.toLocaleString("es-VE", { minimumFractionDigits: 2 })} ${json.moneda || ""}`;
        p.appendChild(total);
      }
      const enlace = document.createElement("a");
      enlace.className = "boton";
      enlace.href = json.borrador;
      enlace.textContent = "Crear presupuesto en borrador";
      p.appendChild(enlace);
      historial.push({ rol: "usuario", texto: mensaje }, { rol: "asistente", texto: json.respuesta });
    } catch {
      espera.remove();
      burbuja("error", "Sin conexión con el servidor. Inténtalo de nuevo.");
    } finally {
      boton.disabled = false;
      campo.focus();
    }
  });
});
