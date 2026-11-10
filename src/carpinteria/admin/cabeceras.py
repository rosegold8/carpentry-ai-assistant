"""Cabeceras de seguridad para todo lo que cuelga de /admin (Caddy añade las mismas en producción)."""

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")


async def cabeceras_admin(request, call_next):
    respuesta = await call_next(request)
    ruta = request.url.path
    if ruta == "/admin" or ruta.startswith("/admin/"):
        h = respuesta.headers
        h["X-Frame-Options"] = "DENY"
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Robots-Tag"] = "noindex, nofollow"
        h["Referrer-Policy"] = "same-origin"
        if not ruta.startswith("/admin/static/"):
            h["Cache-Control"] = "no-store"
            # Los PDF se abren con el visor del navegador, que una CSP estricta bloquearía.
            if not ruta.startswith("/admin/archivos/"):
                h["Content-Security-Policy"] = CSP
    return respuesta
