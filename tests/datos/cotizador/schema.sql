-- =====================================================================
-- Cotizador de carpintería · esquema SQLite (>= 3.35)
-- Convenciones:
--   * Importes en EUR. Costes SIEMPRE sin IVA; el IVA se aplica al final.
--   * Fechas en ISO-8601 (YYYY-MM-DD).
--   * Cada material tiene UNA unidad base (m2, m, kg, l, ud). Los
--     proveedores venden en otras unidades (pliego, barra, caja, bote,
--     rollo...) y material_proveedor.factor_a_base las convierte.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------- Catálogos -------------------------------------------------
CREATE TABLE unidad (
  codigo  TEXT PRIMARY KEY,
  nombre  TEXT NOT NULL,
  es_base INTEGER NOT NULL DEFAULT 0 CHECK (es_base IN (0,1))
);

CREATE TABLE categoria (
  id     INTEGER PRIMARY KEY,
  nombre TEXT NOT NULL UNIQUE
);

-- ---------- Proveedores -----------------------------------------------
CREATE TABLE proveedor (
  id                     INTEGER PRIMARY KEY,
  nombre                 TEXT NOT NULL UNIQUE,
  url                    TEXT NOT NULL,
  contacto_nombre        TEXT,
  contacto_email         TEXT,
  contacto_telefono      TEXT,
  envio_condiciones      TEXT,
  envio_coste_eur        REAL CHECK (envio_coste_eur IS NULL OR envio_coste_eur >= 0),
  envio_gratis_desde_eur REAL CHECK (envio_gratis_desde_eur IS NULL OR envio_gratis_desde_eur >= 0),
  plazo_entrega_dias_min INTEGER CHECK (plazo_entrega_dias_min IS NULL OR plazo_entrega_dias_min >= 0),
  plazo_entrega_dias_max INTEGER,
  activo                 INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
  CHECK (plazo_entrega_dias_max IS NULL OR plazo_entrega_dias_min IS NULL
         OR plazo_entrega_dias_max >= plazo_entrega_dias_min)
);

-- ---------- Materiales (genéricos, independientes del proveedor) -------
CREATE TABLE material (
  id           INTEGER PRIMARY KEY,
  codigo       TEXT NOT NULL UNIQUE,                 -- código interno
  nombre       TEXT NOT NULL,
  categoria_id INTEGER NOT NULL REFERENCES categoria(id),
  unidad_base  TEXT NOT NULL REFERENCES unidad(codigo),
  largo_mm     REAL CHECK (largo_mm  IS NULL OR largo_mm  > 0),
  ancho_mm     REAL CHECK (ancho_mm  IS NULL OR ancho_mm  > 0),
  grosor_mm    REAL CHECK (grosor_mm IS NULL OR grosor_mm > 0),
  especie_tipo TEXT,                                 -- pino, MDF, aglomerado melaminado...
  notas        TEXT,
  activo       INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1))
);
CREATE INDEX ix_material_categoria ON material(categoria_id);

-- ---------- Oferta: cómo vende cada proveedor cada material ------------
CREATE TABLE material_proveedor (
  id            INTEGER PRIMARY KEY,
  material_id   INTEGER NOT NULL REFERENCES material(id),
  proveedor_id  INTEGER NOT NULL REFERENCES proveedor(id),
  referencia    TEXT NOT NULL,                       -- código/SKU del proveedor
  unidad_venta  TEXT NOT NULL REFERENCES unidad(codigo),
  factor_a_base REAL NOT NULL CHECK (factor_a_base > 0), -- unidades base por unidad de venta
  url_producto  TEXT,
  activo        INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
  UNIQUE (proveedor_id, referencia)
);
CREATE INDEX ix_mp_material  ON material_proveedor(material_id);
CREATE INDEX ix_mp_proveedor ON material_proveedor(proveedor_id);

-- ---------- Histórico de precios (solo se inserta, no se modifica) -----
CREATE TABLE precio (
  id                    INTEGER PRIMARY KEY,
  material_proveedor_id INTEGER NOT NULL REFERENCES material_proveedor(id),
  precio_unidad_venta   REAL NOT NULL CHECK (precio_unidad_venta >= 0), -- tal cual en la web
  incluye_iva           INTEGER NOT NULL DEFAULT 1 CHECK (incluye_iva IN (0,1)),
  iva_pct               REAL NOT NULL DEFAULT 21 CHECK (iva_pct BETWEEN 0 AND 100),
  en_oferta             INTEGER NOT NULL DEFAULT 0 CHECK (en_oferta IN (0,1)),
  precio_anterior       REAL CHECK (precio_anterior IS NULL OR precio_anterior >= 0), -- precio sin descuento
  fecha_captura         TEXT NOT NULL CHECK (fecha_captura GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  url_origen            TEXT,
  fuente                TEXT NOT NULL DEFAULT 'manual' CHECK (fuente IN ('manual','csv','web')),
  precio_sin_iva        REAL GENERATED ALWAYS AS (
      CASE WHEN incluye_iva = 1 THEN precio_unidad_venta / (1 + iva_pct / 100.0)
           ELSE precio_unidad_venta END) VIRTUAL,
  UNIQUE (material_proveedor_id, fecha_captura),
  CHECK (en_oferta = 1 OR precio_anterior IS NULL)
);
CREATE INDEX ix_precio_mp_fecha ON precio(material_proveedor_id, fecha_captura DESC);

CREATE TRIGGER trg_precio_inmutable
BEFORE UPDATE OF material_proveedor_id, precio_unidad_venta, incluye_iva, iva_pct, fecha_captura ON precio
BEGIN
  SELECT RAISE(ABORT, 'El historico de precios es inmutable: inserta un precio nuevo');
END;

-- Tabla de paso para importar CSV (ver queries.sql, sección 9)
CREATE TABLE importacion_precio (
  proveedor       TEXT NOT NULL,       -- proveedor.nombre
  referencia      TEXT NOT NULL,       -- material_proveedor.referencia
  precio          REAL NOT NULL,
  incluye_iva     INTEGER NOT NULL DEFAULT 1,
  iva_pct         REAL NOT NULL DEFAULT 21,
  en_oferta       INTEGER NOT NULL DEFAULT 0,
  precio_anterior REAL,
  fecha_captura   TEXT NOT NULL,
  url_origen      TEXT
);

-- ---------- Mano de obra ----------------------------------------------
CREATE TABLE tipo_tarea (
  id                  INTEGER PRIMARY KEY,
  codigo              TEXT NOT NULL UNIQUE,    -- corte, cantos, montaje, lijado, acabado
  nombre              TEXT NOT NULL,
  tiempo_estandar_h   REAL CHECK (tiempo_estandar_h IS NULL OR tiempo_estandar_h >= 0),
  referencia_tiempo   TEXT                     -- "por pliego", "por m de canto"...
);

CREATE TABLE tarifa_hora (                      -- histórico de tarifas
  id             INTEGER PRIMARY KEY,
  tipo_tarea_id  INTEGER NOT NULL REFERENCES tipo_tarea(id),
  eur_hora       REAL NOT NULL CHECK (eur_hora >= 0),   -- COSTE interno por hora
  vigente_desde  TEXT NOT NULL,
  UNIQUE (tipo_tarea_id, vigente_desde)
);

-- ---------- Plantillas de trabajo -------------------------------------
CREATE TABLE plantilla (
  id           INTEGER PRIMARY KEY,
  codigo       TEXT NOT NULL UNIQUE,
  nombre       TEXT NOT NULL,
  tipo_trabajo TEXT NOT NULL CHECK (tipo_trabajo IN
                 ('armario','mesa','estanteria','cocina','puerta','cajonera','otro')),
  descripcion  TEXT
);

CREATE TABLE plantilla_material (
  id           INTEGER PRIMARY KEY,
  plantilla_id INTEGER NOT NULL REFERENCES plantilla(id) ON DELETE CASCADE,
  material_id  INTEGER NOT NULL REFERENCES material(id),
  parte        TEXT NOT NULL DEFAULT '',          -- "Carcasa", "Trasera"...
  cantidad     REAL NOT NULL CHECK (cantidad > 0), -- NETA, en la unidad base del material
  merma_pct    REAL NOT NULL DEFAULT 0 CHECK (merma_pct BETWEEN 0 AND 100),
  UNIQUE (plantilla_id, material_id, parte)
);
CREATE INDEX ix_pm_plantilla ON plantilla_material(plantilla_id);

CREATE TABLE plantilla_tarea (
  plantilla_id  INTEGER NOT NULL REFERENCES plantilla(id) ON DELETE CASCADE,
  tipo_tarea_id INTEGER NOT NULL REFERENCES tipo_tarea(id),
  horas         REAL NOT NULL CHECK (horas > 0),
  PRIMARY KEY (plantilla_id, tipo_tarea_id)
);

-- ---------- Clientes y presupuestos -----------------------------------
CREATE TABLE cliente (
  id        INTEGER PRIMARY KEY,
  nombre    TEXT NOT NULL,
  nif       TEXT,
  email     TEXT,
  telefono  TEXT,
  direccion TEXT
);

CREATE TABLE presupuesto (
  id             INTEGER PRIMARY KEY,
  numero         TEXT NOT NULL UNIQUE,
  cliente_id     INTEGER NOT NULL REFERENCES cliente(id),
  plantilla_id   INTEGER REFERENCES plantilla(id),
  revision_de_id INTEGER REFERENCES presupuesto(id),   -- presupuesto del que es revisión
  fecha          TEXT NOT NULL,
  validez_dias   INTEGER NOT NULL DEFAULT 30 CHECK (validez_dias > 0),
  estado         TEXT NOT NULL DEFAULT 'borrador'
                 CHECK (estado IN ('borrador','enviado','aceptado','rechazado','caducado')),
  descuento_pct  REAL NOT NULL DEFAULT 0  CHECK (descuento_pct BETWEEN 0 AND 100),
  iva_pct        REAL NOT NULL DEFAULT 21 CHECK (iva_pct BETWEEN 0 AND 100),
  notas          TEXT
);
CREATE INDEX ix_presupuesto_cliente ON presupuesto(cliente_id);

-- Cada línea guarda una COPIA del coste usado (coste_unitario) + referencia
-- al precio del histórico (precio_origen_id) → el presupuesto no cambia
-- aunque el mercado suba.  coste = precio de compra; venta = coste + margen.
CREATE TABLE presupuesto_linea (
  id                    INTEGER PRIMARY KEY,
  presupuesto_id        INTEGER NOT NULL REFERENCES presupuesto(id) ON DELETE CASCADE,
  orden                 INTEGER NOT NULL DEFAULT 0,
  tipo                  TEXT NOT NULL CHECK (tipo IN ('material','mano_obra','otro')),
  descripcion           TEXT NOT NULL,
  material_proveedor_id INTEGER REFERENCES material_proveedor(id),
  tipo_tarea_id         INTEGER REFERENCES tipo_tarea(id),
  precio_origen_id      INTEGER REFERENCES precio(id),
  unidad                TEXT NOT NULL,                       -- unidad base o 'h'
  cantidad              REAL NOT NULL CHECK (cantidad >= 0), -- neta
  merma_pct             REAL NOT NULL DEFAULT 0 CHECK (merma_pct BETWEEN 0 AND 100),
  coste_unitario        REAL NOT NULL CHECK (coste_unitario >= 0), -- € sin IVA por unidad
  margen_pct            REAL NOT NULL DEFAULT 0 CHECK (margen_pct >= 0),
  cantidad_total REAL GENERATED ALWAYS AS (cantidad * (1 + merma_pct / 100.0)) VIRTUAL,
  coste_total    REAL GENERATED ALWAYS AS (ROUND(cantidad * (1 + merma_pct / 100.0) * coste_unitario, 2)) VIRTUAL,
  venta_total    REAL GENERATED ALWAYS AS (ROUND(ROUND(cantidad * (1 + merma_pct / 100.0) * coste_unitario, 2) * (1 + margen_pct / 100.0), 2)) VIRTUAL,
  CHECK (tipo <> 'material'  OR material_proveedor_id IS NOT NULL),
  CHECK (tipo <> 'mano_obra' OR tipo_tarea_id IS NOT NULL)
);
CREATE INDEX ix_linea_presupuesto ON presupuesto_linea(presupuesto_id);

-- Solo se editan líneas de presupuestos en borrador (para cambiar uno enviado: revisión nueva)
CREATE TRIGGER trg_linea_bloqueo_upd BEFORE UPDATE ON presupuesto_linea
WHEN (SELECT estado FROM presupuesto WHERE id = OLD.presupuesto_id) <> 'borrador'
BEGIN SELECT RAISE(ABORT, 'Presupuesto no editable (no esta en borrador): crea una revision'); END;

CREATE TRIGGER trg_linea_bloqueo_del BEFORE DELETE ON presupuesto_linea
WHEN (SELECT estado FROM presupuesto WHERE id = OLD.presupuesto_id) <> 'borrador'
BEGIN SELECT RAISE(ABORT, 'Presupuesto no editable (no esta en borrador): crea una revision'); END;

-- ---------- Vistas -----------------------------------------------------
-- Último precio capturado de cada oferta, normalizado a € sin IVA por unidad base.
CREATE VIEW v_precio_actual AS
SELECT * FROM (
  SELECT p.id AS precio_id, mp.id AS material_proveedor_id, mp.material_id, mp.proveedor_id,
         pr.nombre AS proveedor, m.codigo AS material_codigo, m.nombre AS material,
         m.unidad_base, mp.unidad_venta, mp.factor_a_base, mp.referencia,
         p.precio_unidad_venta, p.incluye_iva, p.iva_pct, p.en_oferta, p.precio_anterior,
         p.precio_sin_iva / mp.factor_a_base AS precio_base_sin_iva,
         p.fecha_captura, COALESCE(p.url_origen, mp.url_producto) AS url,
         ROW_NUMBER() OVER (PARTITION BY p.material_proveedor_id
                            ORDER BY p.fecha_captura DESC, p.id DESC) AS rn
  FROM precio p
  JOIN material_proveedor mp ON mp.id = p.material_proveedor_id AND mp.activo = 1
  JOIN proveedor pr ON pr.id = mp.proveedor_id AND pr.activo = 1
  JOIN material  m  ON m.id  = mp.material_id
) WHERE rn = 1;

-- Oferta más barata vigente por material
CREATE VIEW v_mejor_precio_actual AS
SELECT * FROM (
  SELECT v.*, ROW_NUMBER() OVER (PARTITION BY material_id
                                 ORDER BY precio_base_sin_iva, fecha_captura DESC) AS rk
  FROM v_precio_actual v
) WHERE rk = 1;

-- Tarifa vigente por tipo de tarea
CREATE VIEW v_tarifa_actual AS
SELECT * FROM (
  SELECT t.id AS tarifa_id, t.tipo_tarea_id, tt.codigo, tt.nombre, t.eur_hora, t.vigente_desde,
         ROW_NUMBER() OVER (PARTITION BY t.tipo_tarea_id ORDER BY t.vigente_desde DESC) AS rn
  FROM tarifa_hora t JOIN tipo_tarea tt ON tt.id = t.tipo_tarea_id
) WHERE rn = 1;

-- Totales de cada presupuesto (derivados de las líneas guardadas)
CREATE VIEW v_presupuesto_totales AS
SELECT pr.id AS presupuesto_id, pr.numero, pr.fecha, pr.estado, c.nombre AS cliente,
       ROUND(COALESCE(SUM(CASE WHEN l.tipo='material'  THEN l.coste_total END),0),2) AS coste_materiales,
       ROUND(COALESCE(SUM(CASE WHEN l.tipo='mano_obra' THEN l.coste_total END),0),2) AS coste_mano_obra,
       ROUND(COALESCE(SUM(l.coste_total),0),2)  AS coste_total,
       ROUND(COALESCE(SUM(l.venta_total),0),2)  AS subtotal_venta,
       pr.descuento_pct,
       ROUND(COALESCE(SUM(l.venta_total),0) * pr.descuento_pct / 100.0, 2) AS descuento_eur,
       ROUND(COALESCE(SUM(l.venta_total),0) * (1 - pr.descuento_pct / 100.0), 2) AS base_imponible,
       pr.iva_pct,
       ROUND(COALESCE(SUM(l.venta_total),0) * (1 - pr.descuento_pct / 100.0) * pr.iva_pct / 100.0, 2) AS iva_eur,
       ROUND(COALESCE(SUM(l.venta_total),0) * (1 - pr.descuento_pct / 100.0) * (1 + pr.iva_pct / 100.0), 2) AS total,
       ROUND(COALESCE(SUM(l.venta_total),0) * (1 - pr.descuento_pct / 100.0) - COALESCE(SUM(l.coste_total),0), 2) AS beneficio
FROM presupuesto pr
JOIN cliente c ON c.id = pr.cliente_id
LEFT JOIN presupuesto_linea l ON l.presupuesto_id = pr.id
GROUP BY pr.id;
