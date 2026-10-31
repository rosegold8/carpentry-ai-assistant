-- =====================================================================
-- Base de datos de ejemplo: clientes de Carpintería El Roble Dorado
-- Motor: SQLite 3 (probado con DB Browser for SQLite 3.13 y con el
--        módulo sqlite3 de Python).
--
-- Todos los datos son FICTICIOS:
--   * Los correos usan example.com (dominio reservado, RFC 2606), salvo uno
--     de ejemplo con example.es.
--   * Los teléfonos usan el rango 555-0100 a 555-0199, reservado para
--     ficción en el plan de numeración de Norteamérica.
--
-- El script se puede ejecutar varias veces: borra la tabla y la vuelve
-- a crear con las mismas 20 filas.
-- =====================================================================

DROP TABLE IF EXISTS clientes;

CREATE TABLE clientes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT    NOT NULL,
    apellidos      TEXT    NOT NULL,
    email          TEXT    NOT NULL UNIQUE
                           CHECK (email GLOB '*@example.*'),
    telefono       TEXT    NOT NULL,
    ciudad         TEXT    NOT NULL,
    fecha_registro TEXT    NOT NULL  -- formato ISO 8601: AAAA-MM-DD
                           CHECK (date(fecha_registro) = fecha_registro),
    activo         INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1))
);

CREATE INDEX idx_clientes_ciudad ON clientes (ciudad);

INSERT INTO clientes (nombre, apellidos, email, telefono, ciudad, fecha_registro, activo) VALUES
    ('Lucía',     'Marrero Vidal',     'lucia.marrero@example.com',     '+1 555-0101', 'Madrid',          '2025-01-14', 1),
    ('Andrés',    'Quintero Salas',    'andres.quintero@example.com',   '+1 555-0102', 'Sevilla',         '2025-02-03', 1),
    ('Valeria',   'Ibarra Montes',     'valeria.ibarra@example.com',    '+1 555-0103', 'Valencia',        '2025-02-27', 1),
    ('Tomás',     'Ferrán Ocaña',      'tomas.ferran@example.com',      '+1 555-0104', 'Barcelona',       '2025-03-18', 0),
    ('Inés',      'Robledo Cuesta',    'ines.robledo@example.com',      '+1 555-0105', 'Bilbao',          '2025-04-09', 1),
    ('Martín',    'Escobar Llano',     'martin.escobar@example.com',    '+1 555-0106', 'Zaragoza',        '2025-04-30', 1),
    ('Carla',     'Navarro Peña',      'carla.navarro@example.com',     '+1 555-0107', 'Málaga',          '2025-05-22', 1),
    ('Diego',     'Almansa Rey',       'diego.almansa@example.com',     '+1 555-0108', 'Murcia',          '2025-06-11', 1),
    ('Elena',     'Cifuentes Mora',    'elena.cifuentes@example.com',   '+1 555-0109', 'Palma',           '2025-07-02', 0),
    ('Hugo',      'Tejada Barrios',    'hugo.tejada@example.com',       '+1 555-0110', 'Las Palmas',      '2025-07-25', 1),
    ('Sofía',     'Arranz Villalba',   'sofia.arranz@example.com',      '+1 555-0111', 'Valladolid',      '2025-08-19', 1),
    ('Pablo',     'Mediavilla Cano',   'pablo.mediavilla@example.com',  '+1 555-0112', 'Vigo',            '2025-09-08', 1),
    ('Noelia',    'Garrido Esteve',    'noelia.garrido@example.com',    '+1 555-0113', 'Gijón',           '2025-10-01', 1),
    ('Raúl',      'Peñalver Solís',    'raul.penalver@example.com',     '+1 555-0114', 'Granada',         '2025-10-27', 1),
    ('Marina',    'Olmedo Gascón',     'marina.olmedo@example.com',     '+1 555-0115', 'Alicante',        '2025-11-15', 1),
    ('Javier',    'Luján Carrasco',    'javier.lujan@example.com',      '+1 555-0116', 'Córdoba',         '2025-12-04', 0),
    ('Alba',      'Sotomayor Riera',   'alba.sotomayor@example.com',    '+1 555-0117', 'Santander',       '2026-01-20', 1),
    ('Iván',      'Berrocal Nieto',    'ivan.berrocal@example.com',     '+1 555-0118', 'Salamanca',       '2026-02-12', 1),
    ('Claudia',   'Echeverría Prats',  'claudia.echeverria@example.es','+1 555-0119', 'Pamplona',        '2026-03-09', 1),
    ('Óscar',     'Villaseñor Duran',  'oscar.villasenor@example.com',  '+1 555-0120', 'Toledo',          '2026-04-16', 1);

-- Comprobación rápida (debe devolver 20):
-- SELECT COUNT(*) FROM clientes;
