# Design tokens del rediseño

Extraídos de https://dennypratama.com/ (variables CSS de `:root` y estilos computados, 2026-11-15)
como **referencia de estilo**. No se toma de ahí ni la tipografía, ni textos, ni imágenes, ni la marca.

## Tipografía (se conserva la de la web actual)

| Uso | Familia | Pesos |
|---|---|---|
| Texto y titulares | Poppins | 300 (base y titulares), 400, 500 (etiquetas, botones), 600 (rótulo del cursor) |
| Énfasis en cursiva (`<em>`) y cifras de precio | Instrument Serif | 400, normal e itálica |

Una sola carga de Google Fonts, la misma URL que hoy
(`Instrument+Serif:ital@0;1` y `Poppins:wght@300;400;500;600`, `display=swap`).
La referencia usa Archivo: **no se adopta**.

## Color

| Token | Valor | Origen |
|---|---|---|
| `--ink` | `#0C0C0B` | fondo dominante (referencia) |
| `--ink-2` | `#151514` | superficies elevadas |
| `--ink-3` | `#1F1F1D` | superficies / hover |
| `--bone` | `#ECEAE4` | texto principal |
| `--bone-2` | `#C9C6BE` | texto secundario |
| `--mute` | `#8C8A84` | etiquetas, numeración |
| `--dim` | `#3B3A36` | texto apagado / trazos |
| `--line` | `rgba(236,234,228,.14)` | líneas finas |
| `--line-2` | `rgba(236,234,228,.28)` | líneas marcadas |
| `--ok` | `#3CCF7D` | estado correcto |
| `--accent` | **`#C8914F` (roble miel)** | propio; sustituye al rojo `#FF4F2B` de la referencia |

Acento, dos opciones evaluadas sobre `#0C0C0B`:

- **A · Roble miel `#C8914F`** — contraste ≈ 7,1:1 (AA y AAA en texto normal). **Elegida.**
- B · Cedro cobrizo `#B5652F` — contraste ≈ 4,5:1 (justo en el límite AA; solo valdría para texto grande).

## Espaciado y maqueta

| Token | Valor |
|---|---|
| `--wrap` | 1680px |
| `--pad` (margen lateral) | 48px escritorio → 16–20px móvil |
| `--gut` | 24px |
| `--sec` / `--sec-s` | 160px / 112px (separación entre secciones) |
| `--blk-l` / `--blk` / `--blk-s` | 96px / 64px / 40px |
| Escala base | 4 · 8 · 12 · 16 · 24 · 32 px |
| `--nav-h` | 80px |

## Radios y bordes

`--r-s` 4px · `--r-m` 8px · `--r-l` 16px · `--r-full` 999px. Bordes de 1px con `--line` / `--line-2`.

## Escala tipográfica (tamaños de la referencia, aplicados a Poppins)

label 14/20 · sm 12/16 · body 16/24 · lead 20/28 · h4 24/32 · h3 32/36 · h2 48/52 · h1 64/64 ·
display 72–112 · mega 160/136 · giga 192/160. Tracking negativo en titulares (≈ −0,03em a −0,06em).
Se ajustará a la métrica de Poppins 300 (más ancha que Archivo) con `clamp()`.

## Movimiento

| Token | Valor | Uso |
|---|---|---|
| `--e-out` | `cubic-bezier(.16, 1, .3, 1)` | entradas, hovers, revelados |
| `--e-io` | `cubic-bezier(.83, 0, .17, 1)` | cortinas, transiciones de página |
| `--d-fast` | 0.2s | hover de color |
| `--d-mid` | 0.45–0.6s | microinteracciones |
| `--d-slow` | 0.9–0.95s | revelado de texto por líneas |

Solo `transform` y `opacity`. Con `prefers-reduced-motion: reduce` se desactiva todo y el contenido se muestra estático.
