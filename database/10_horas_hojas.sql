-- =============================================================================
-- 10 - Horas-hombre respaldadas por hojas de servicio
-- =============================================================================
-- `obras.horas_hombre_totales` se declaraba a mano en el seed sin hojas que lo
-- respaldaran: OB-2026-038 mostraba 16.50 h y sus hojas sumaban 5.50 h, así que
-- no había trazabilidad de dónde salían esas horas. Este parche agrega las
-- hojas históricas de las tres obras del seed y sincroniza la columna con la
-- suma real. A partir de acá toda hora declarada tiene una hoja que la respalda.
--
-- Idempotente: las hojas se insertan por `uuid_offline_pwa` (UNIQUE) y el
-- sincronizado solo actualiza las obras que quedaron descuadradas.
-- Ejecutar ANTES de desplegar el código (o junto con la demo).
-- =============================================================================

INSERT INTO hojas_servicio (id_obra, id_tecnico, uuid_offline_pwa, fecha_inicio, fecha_termino, horas_hombre_registradas, gps_latitud, gps_longitud, sincronizado_offline, observaciones) VALUES
(1, 5, 'c4f1a820-91b2-4e11-8a55-001928374701', NOW() - INTERVAL '17 days', NOW() - INTERVAL '17 days' + INTERVAL '6 hours', 4.00, -36.606600, -72.103400, TRUE, 'Mantención preventiva de compresores y revisión de fugas.'),
(1, 5, 'c4f1a820-91b2-4e11-8a55-001928374702', NOW() - INTERVAL '12 days', NOW() - INTERVAL '12 days' + INTERVAL '5 hours', 4.00, -36.606600, -72.103400, TRUE, 'Cambio de filtros y ajuste de presostatos.'),
(1, 5, 'c4f1a820-91b2-4e11-8a55-001928374703', NOW() - INTERVAL '8 days',  NOW() - INTERVAL '8 days'  + INTERVAL '4 hours', 3.50, -36.606600, -72.103400, TRUE, 'Reparación de fuga en la línea de succión.'),
(1, 5, 'c4f1a820-91b2-4e11-8a55-001928374704', NOW() - INTERVAL '5 days',  NOW() - INTERVAL '5 days'  + INTERVAL '4 hours', 3.00, -36.606600, -72.103400, TRUE, 'Prueba de estanqueidad y puesta en marcha.'),
(2, 5, 'c4f1a820-91b2-4e11-8a55-001928374705', NOW() - INTERVAL '6 days',  NOW() - INTERVAL '6 days'  + INTERVAL '5 hours', 4.50, -36.424600, -71.935000, TRUE, 'Limpieza de evaporadores y calibración de sensores.'),
(2, 5, 'c4f1a820-91b2-4e11-8a55-001928374706', NOW() - INTERVAL '3 days',  NOW() - INTERVAL '3 days'  + INTERVAL '4 hours', 3.50, -36.424600, -71.935000, TRUE, 'Reemplazo de válvula de expansión.'),
(3, 5, 'c4f1a820-91b2-4e11-8a55-001928374707', NOW() - INTERVAL '30 days', NOW() - INTERVAL '30 days' + INTERVAL '6 hours', 6.00, -36.626000, -71.830000, TRUE, 'Reparación del tablero eléctrico de emergencia y prueba de protecciones.')
ON CONFLICT (uuid_offline_pwa) DO NOTHING;

-- Sincroniza la columna con la suma de hojas de las obras del seed. Si alguna
-- obra ya tenía las hojas (seed nuevo), no la toca.
UPDATE obras o
   SET horas_hombre_totales = t.suma
  FROM (
        SELECT id_obra, COALESCE(SUM(horas_hombre_registradas), 0) AS suma
          FROM hojas_servicio
         GROUP BY id_obra
       ) t
 WHERE o.id_obra = t.id_obra
   AND o.codigo_obra IN ('OB-2026-038', 'OB-2026-039', 'OB-2026-032')
   AND o.horas_hombre_totales <> t.suma;

-- Verificación: no debe devolver filas.
SELECT o.codigo_obra,
       o.horas_hombre_totales                      AS horas_declaradas,
       COALESCE(SUM(h.horas_hombre_registradas), 0) AS suma_hojas
  FROM obras o
  LEFT JOIN hojas_servicio h ON h.id_obra = o.id_obra
 WHERE o.codigo_obra IN ('OB-2026-038', 'OB-2026-039', 'OB-2026-032')
 GROUP BY o.id_obra, o.codigo_obra, o.horas_hombre_totales
HAVING o.horas_hombre_totales <> COALESCE(SUM(h.horas_hombre_registradas), 0);
