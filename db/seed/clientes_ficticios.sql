-- Datos de ejemplo (ficticios). Ejecútalo una vez desde HeidiSQL sobre Database_Carpentry,
-- después de `alembic upgrade head`.
USE `Database_Carpentry`;

INSERT INTO clientes (nombre, email, telefono, ciudad) VALUES
('Laura Gómez',       'laura.gomez@example.com',   '555-0101', 'Madrid'),
('Carlos Ruiz',       'carlos.ruiz@example.com',   '555-0102', 'Toledo'),
('Marta Sánchez',     'marta.sanchez@example.com', '555-0103', 'Segovia'),
('Reformas Norte SL', 'contacto@example.org',      '555-0104', 'Alcalá de Henares'),
('Javier Molina',     'javier.molina@example.com', '555-0105', 'Getafe');

-- Tipos de IVA habituales para poder crear productos y presupuestos desde el primer día.
INSERT INTO impuestos (nombre, porcentaje) VALUES
('IVA general', 21.00),
('IVA reducido', 10.00),
('IVA superreducido', 4.00);
