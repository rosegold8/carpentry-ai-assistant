-- =====================================================================
-- Datos de ejemplo. LOS PRECIOS, PLAZOS Y CONDICIONES SON FICTICIOS:
-- sustituir por los reales de cada web antes de presupuestar.
-- =====================================================================
PRAGMA foreign_keys = ON;

INSERT INTO unidad(codigo, nombre, es_base) VALUES
 ('m2','metro cuadrado',1), ('m','metro lineal',1), ('kg','kilogramo',1),
 ('l','litro',1), ('ud','unidad',1), ('h','hora',0),
 ('pliego','tablero completo 2440x1220 (2,9768 m2)',0), ('barra','barra/listón',0),
 ('caja','caja',0), ('bote','bote/lata',0), ('rollo','rollo',0), ('paquete','paquete',0);

INSERT INTO categoria(id, nombre) VALUES
 (1,'tablero'),(2,'madera maciza'),(3,'herraje'),(4,'tornillería'),
 (5,'adhesivo'),(6,'acabado'),(7,'canto');

INSERT INTO proveedor(id,nombre,url,envio_condiciones,envio_coste_eur,envio_gratis_desde_eur,plazo_entrega_dias_min,plazo_entrega_dias_max) VALUES
 (1,'Esteba','https://www.esteba.com/es','Envío a península (ejemplo, verificar)',6.90,150,2,4),
 (2,'Obramat','https://www.obramat.es/','Recogida en tienda o envío; tableros por transporte especial (ejemplo)',39.00,300,3,7),
 (3,'Leroy Merlin','https://www.leroymerlin.es/','Recogida en tienda gratis o envío a domicilio (ejemplo)',29.90,250,2,6);

-- Materiales (unidad_base: m2 tableros, m listones/canto/varilla, l líquidos, ud resto)
INSERT INTO material(id,codigo,nombre,categoria_id,unidad_base,largo_mm,ancho_mm,grosor_mm,especie_tipo) VALUES
 (1,'AGL-16','Aglomerado crudo 16 mm',1,'m2',2440,1220,16,'aglomerado'),
 (2,'AGL-MEL-16','Aglomerado melaminado blanco 16 mm',1,'m2',2440,1220,16,'aglomerado melaminado'),
 (3,'AGL-MEL-19','Aglomerado melaminado blanco 19 mm',1,'m2',2440,1220,19,'aglomerado melaminado'),
 (4,'MDF-10','MDF crudo 10 mm',1,'m2',2440,1220,10,'MDF'),
 (5,'MDF-16','MDF crudo 16 mm',1,'m2',2440,1220,16,'MDF'),
 (6,'MDF-19','MDF crudo 19 mm',1,'m2',2440,1220,19,'MDF'),
 (7,'PINO-LIST-4545','Listón de pino cepillado 45x45 mm',2,'m',NULL,45,45,'pino'),
 (8,'PINO-TABLA-20x200','Tabla de pino 20x200 mm',2,'m',NULL,200,20,'pino'),
 (9,'PINO-TAB-18','Tablero de pino macizo alistonado 18 mm',2,'m2',2000,600,18,'pino'),
 (10,'BIS-35-CS','Bisagra de cazoleta 35 mm cierre suave',3,'ud',NULL,NULL,NULL,'acero'),
 (11,'TIRADOR-128','Tirador acero inox 128 mm',3,'ud',128,NULL,NULL,'acero inox'),
 (12,'VARILLA-25','Varilla de armario cromada Ø25 mm',3,'m',NULL,NULL,NULL,'acero cromado'),
 (13,'TOR-4x40','Tornillo aglomerado 4x40 mm',4,'ud',40,NULL,NULL,'acero zincado'),
 (14,'TOR-35x30','Tornillo aglomerado 3,5x30 mm',4,'ud',30,NULL,NULL,'acero zincado'),
 (15,'COLA-D3','Cola blanca de carpintero D3',5,'l',NULL,NULL,NULL,'PVAc D3'),
 (16,'BARNIZ-AGUA','Barniz al agua incoloro mate',6,'l',NULL,NULL,NULL,'al agua'),
 (17,'CANTO-22-BL','Canto melamina blanco 22 mm precolado',7,'m',NULL,22,NULL,'melamina');

-- Ofertas (id, material, proveedor, ref, unidad_venta, factor a unidad base)
INSERT INTO material_proveedor(id,material_id,proveedor_id,referencia,unidad_venta,factor_a_base) VALUES
 (1,1,2,'OB-AGL16','pliego',2.9768),(2,1,3,'LM-AGL16','pliego',2.9768),
 (3,2,2,'OB-MEL16','pliego',2.9768),(4,2,3,'LM-MEL16','pliego',2.9768),
 (5,3,2,'OB-MEL19','pliego',2.9768),(6,3,3,'LM-MEL19','pliego',2.9768),
 (7,4,2,'OB-MDF10','pliego',2.9768),(8,4,3,'LM-MDF10','pliego',2.9768),
 (9,5,2,'OB-MDF16','pliego',2.9768),(10,5,3,'LM-MDF16','pliego',2.9768),
 (11,6,2,'OB-MDF19','pliego',2.9768),(12,6,3,'LM-MDF19','pliego',2.9768),
 (13,7,2,'OB-LIST4545','barra',2.4),(14,7,3,'LM-LIST4545','barra',2.4),
 (15,8,2,'OB-TABLA20','barra',2.4),(16,8,3,'LM-TABLA20','barra',2.0),
 (17,9,2,'OB-PINOTAB18','ud',1.2),(18,9,3,'LM-PINOTAB18','ud',1.2),
 (19,10,1,'ES-BIS35','ud',1),(20,10,2,'OB-BIS35','paquete',2),(21,10,3,'LM-BIS35','ud',1),
 (22,11,1,'ES-TIR128','ud',1),(23,11,3,'LM-TIR128','ud',1),
 (24,12,1,'ES-VAR25','barra',2.0),(25,12,3,'LM-VAR25','barra',1.0),
 (26,13,1,'ES-T440','caja',200),(27,13,2,'OB-T440','caja',100),(28,13,3,'LM-T440','caja',200),
 (29,14,1,'ES-T3530','caja',200),(30,14,2,'OB-T3530','caja',500),
 (31,15,1,'ES-COLA075','bote',0.75),(32,15,2,'OB-COLA5','bote',5),(33,15,3,'LM-COLA1','bote',1),
 (34,16,1,'ES-BARN075','bote',0.75),(35,16,2,'OB-BARN25','bote',2.5),(36,16,3,'LM-BARN4','bote',4),
 (37,17,2,'OB-CANTO50','rollo',50),(38,17,3,'LM-CANTO25','rollo',25);

-- Histórico de precios (IVA incluido, 21 %). Carga vía tabla temporal.
CREATE TEMP TABLE tmp_p(mp INTEGER, fecha TEXT, precio REAL, oferta INTEGER, anterior REAL);
INSERT INTO tmp_p VALUES
 -- 15-sep-2026
 (1,'2026-09-15',24.90,0,NULL),(2,'2026-09-15',26.50,0,NULL),(3,'2026-09-15',38.90,0,NULL),
 (4,'2026-09-15',37.50,0,NULL),(5,'2026-09-15',44.90,0,NULL),(6,'2026-09-15',46.50,0,NULL),
 (7,'2026-09-15',14.90,0,NULL),(8,'2026-09-15',15.95,0,NULL),(9,'2026-09-15',25.90,0,NULL),
 (10,'2026-09-15',27.50,0,NULL),(11,'2026-09-15',31.90,0,NULL),(12,'2026-09-15',30.95,0,NULL),
 (13,'2026-09-15',7.95,0,NULL),(14,'2026-09-15',8.40,0,NULL),(15,'2026-09-15',11.90,0,NULL),
 (16,'2026-09-15',10.20,0,NULL),(17,'2026-09-15',36.90,0,NULL),(18,'2026-09-15',35.95,0,NULL),
 (19,'2026-09-15',2.45,0,NULL),(20,'2026-09-15',4.50,0,NULL),(21,'2026-09-15',2.75,0,NULL),
 (22,'2026-09-15',3.90,0,NULL),(23,'2026-09-15',4.25,0,NULL),(24,'2026-09-15',9.90,0,NULL),
 (25,'2026-09-15',5.50,0,NULL),(26,'2026-09-15',8.50,0,NULL),(27,'2026-09-15',5.20,0,NULL),
 (28,'2026-09-15',9.10,0,NULL),(29,'2026-09-15',6.90,0,NULL),(30,'2026-09-15',12.90,0,NULL),
 (31,'2026-09-15',4.95,0,NULL),(32,'2026-09-15',17.90,0,NULL),(33,'2026-09-15',5.99,0,NULL),
 (34,'2026-09-15',11.90,0,NULL),(35,'2026-09-15',28.50,0,NULL),(36,'2026-09-15',42.00,0,NULL),
 (37,'2026-09-15',14.95,0,NULL),(38,'2026-09-15',8.90,0,NULL),
 -- 15-oct-2026 (cambios; 4 y 35 en oferta)
 (1,'2026-10-15',25.90,0,NULL),(3,'2026-10-15',39.90,0,NULL),(4,'2026-10-15',34.90,1,37.50),
 (6,'2026-10-15',45.90,0,NULL),(7,'2026-10-15',15.50,0,NULL),(9,'2026-10-15',26.90,0,NULL),
 (11,'2026-10-15',32.90,0,NULL),(13,'2026-10-15',8.25,0,NULL),(15,'2026-10-15',12.50,0,NULL),
 (17,'2026-10-15',38.50,0,NULL),(19,'2026-10-15',2.60,0,NULL),(32,'2026-10-15',18.90,0,NULL),
 (35,'2026-10-15',24.95,1,28.50);

INSERT INTO precio(material_proveedor_id,precio_unidad_venta,incluye_iva,iva_pct,en_oferta,precio_anterior,fecha_captura,url_origen,fuente)
SELECT t.mp, t.precio, 1, 21, t.oferta, t.anterior, t.fecha,
       COALESCE(mp.url_producto, pr.url), 'manual'
FROM tmp_p t
JOIN material_proveedor mp ON mp.id = t.mp
JOIN proveedor pr ON pr.id = mp.proveedor_id;
DELETE FROM tmp_p;

-- Mano de obra
INSERT INTO tipo_tarea(id,codigo,nombre,tiempo_estandar_h,referencia_tiempo) VALUES
 (1,'corte','Corte de tableros',0.5,'por pliego'),
 (2,'cantos','Encolado de cantos',0.15,'por metro de canto'),
 (3,'montaje','Montaje y herrajes',5,'por armario 2 puertas (referencia)'),
 (4,'lijado','Lijado',0.25,'por m2 de superficie'),
 (5,'acabado','Barnizado / acabado',0.35,'por m2 y mano');
INSERT INTO tarifa_hora(tipo_tarea_id,eur_hora,vigente_desde) VALUES
 (1,28,'2026-01-01'),(2,28,'2026-01-01'),(3,32,'2026-01-01'),(4,26,'2026-01-01'),(5,30,'2026-01-01'),
 (1,30,'2026-09-01'),(2,30,'2026-09-01'),(3,34,'2026-09-01'),(4,28,'2026-09-01'),(5,32,'2026-09-01');

-- Plantilla 1: armario 2 puertas 100x200x50 cm (cantidades netas)
INSERT INTO plantilla(id,codigo,nombre,tipo_trabajo,descripcion) VALUES
 (1,'ARM-2P-100','Armario 2 puertas 100x200x50 cm','armario','Melamina 19 mm, trasera MDF 10 mm, 2 baldas, barra de colgar'),
 (2,'EST-PINO-80','Estantería pino 80x180x30 cm','estanteria','Tablero de pino 18 mm, 5 baldas, travesaños traseros, barniz al agua');
INSERT INTO plantilla_material(plantilla_id,material_id,parte,cantidad,merma_pct) VALUES
 (1,3,'Laterales, techo, suelo, baldas y puertas',5.84,10),
 (1,4,'Trasera',2.00,10),
 (1,17,'Cantos visibles',18,10),
 (1,10,'Bisagras (3 por puerta)',6,0),
 (1,11,'Tiradores',2,0),
 (1,12,'Barra de colgar',0.96,5),
 (1,13,'Montaje carcasa',40,5),
 (1,14,'Fijación trasera',30,5),
 (1,15,'Encolado',0.25,0),
 (2,9,'Laterales y baldas',2.23,15),
 (2,7,'Travesaños traseros',1.60,10),
 (2,13,'Montaje',40,5),
 (2,15,'Encolado',0.20,0),
 (2,16,'Barniz 2 manos',0.80,10);
INSERT INTO plantilla_tarea(plantilla_id,tipo_tarea_id,horas) VALUES
 (1,1,2.5),(1,2,3),(1,3,5),(1,4,0.5),(1,5,1),
 (2,1,1.5),(2,3,2.5),(2,4,2),(2,5,2.5);

-- Cliente y presupuesto 2026-0001 (armario) con precios de OCTUBRE:
INSERT INTO cliente(id,nombre,email,telefono) VALUES (1,'María García (ejemplo)','maria@example.com','600000000');
INSERT INTO presupuesto(id,numero,cliente_id,plantilla_id,fecha,validez_dias,estado,descuento_pct,iva_pct)
VALUES (1,'2026-0001',1,1,'2026-10-20',30,'borrador',3,21);

-- Líneas de material: oferta más barata vigente, margen 25 %
INSERT INTO presupuesto_linea(presupuesto_id,orden,tipo,descripcion,material_proveedor_id,precio_origen_id,unidad,cantidad,merma_pct,coste_unitario,margen_pct)
SELECT 1, ROW_NUMBER() OVER (ORDER BY pm.id), 'material',
       m.nombre || ' — ' || b.proveedor, b.material_proveedor_id, b.precio_id,
       m.unidad_base, pm.cantidad, pm.merma_pct, ROUND(b.precio_base_sin_iva,4), 25
FROM plantilla_material pm
JOIN material m ON m.id = pm.material_id
JOIN v_mejor_precio_actual b ON b.material_id = pm.material_id
WHERE pm.plantilla_id = 1;
-- Líneas de mano de obra: tarifa vigente, margen 30 %
INSERT INTO presupuesto_linea(presupuesto_id,orden,tipo,descripcion,tipo_tarea_id,unidad,cantidad,merma_pct,coste_unitario,margen_pct)
SELECT 1, 100 + ROW_NUMBER() OVER (ORDER BY pt.tipo_tarea_id), 'mano_obra',
       t.nombre, pt.tipo_tarea_id, 'h', pt.horas, 0, t.eur_hora, 30
FROM plantilla_tarea pt JOIN v_tarifa_actual t ON t.tipo_tarea_id = pt.tipo_tarea_id
WHERE pt.plantilla_id = 1;
UPDATE presupuesto SET estado = 'enviado' WHERE id = 1;

-- Subidas de NOVIEMBRE (posteriores al presupuesto: no deben afectarlo)
INSERT INTO precio(material_proveedor_id,precio_unidad_venta,fecha_captura,url_origen)
SELECT mp.id, v.p, '2026-11-10', pr.url
FROM (SELECT 9 id, 28.90 p UNION ALL SELECT 3, 41.90 UNION ALL SELECT 37, 16.50) v
JOIN material_proveedor mp ON mp.id = v.id JOIN proveedor pr ON pr.id = mp.proveedor_id;
