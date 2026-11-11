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
