-- Actualiza una base existente para registrar precios al confirmar compras.
BEGIN;

DROP TRIGGER IF EXISTS trg_registrar_historial_precio ON lineas_compra;
DROP FUNCTION IF EXISTS fn_registrar_historial_precio_compra();

ALTER TABLE historial_precios_compra
    ADD COLUMN IF NOT EXISTS provisional BOOLEAN NOT NULL DEFAULT FALSE;

-- Conserva los registros previos de borradores como datos provisionales.
UPDATE historial_precios_compra AS h
SET provisional = TRUE
FROM documentos_compra AS d
WHERE h.id_documento_compra = d.id_documento_compra
  AND d.estado_documento = 'BORRADOR'
  AND NOT h.provisional;

-- Restaura el precio vigente si un borrador lo sobrescribió y hay respaldo.
WITH ultimos_precios AS (
    SELECT DISTINCT ON (id_articulo)
           id_articulo, costo_unitario_tasado, fecha_actualizacion, provisional
    FROM historial_precios_compra
    ORDER BY id_articulo, fecha_actualizacion DESC, id_historial_precio DESC
)
UPDATE articulos AS a
SET ultimo_costo_compra = confirmado.costo_unitario_tasado,
    precio_lista = COALESCE(lista.precio_lista_referencia, a.precio_lista),
    fecha_ultima_actualizacion_precio = confirmado.fecha_actualizacion
FROM ultimos_precios AS ultimo
JOIN LATERAL (
    SELECT costo_unitario_tasado, fecha_actualizacion
    FROM historial_precios_compra
    WHERE id_articulo = ultimo.id_articulo AND NOT provisional
    ORDER BY fecha_actualizacion DESC, id_historial_precio DESC
    LIMIT 1
) AS confirmado ON TRUE
LEFT JOIN LATERAL (
    SELECT precio_lista_referencia
    FROM historial_precios_compra
    WHERE id_articulo = ultimo.id_articulo
      AND NOT provisional AND precio_lista_referencia > 0
    ORDER BY fecha_actualizacion DESC, id_historial_precio DESC
    LIMIT 1
) AS lista ON TRUE
WHERE a.id_articulo = ultimo.id_articulo
  AND ultimo.provisional
  AND a.fecha_ultima_actualizacion_precio = ultimo.fecha_actualizacion
  AND a.ultimo_costo_compra = ultimo.costo_unitario_tasado;

CREATE OR REPLACE VIEW vw_ultimos_3_precios_articulos AS
SELECT id_articulo, id_documento_compra, costo_unitario_tasado,
       precio_lista_referencia, fecha_actualizacion, posicion_precio
FROM (
    SELECT id_articulo, id_documento_compra, costo_unitario_tasado,
           precio_lista_referencia, fecha_actualizacion,
           ROW_NUMBER() OVER (
               PARTITION BY id_articulo
               ORDER BY fecha_actualizacion DESC, id_historial_precio DESC
           ) AS posicion_precio
    FROM historial_precios_compra
    WHERE NOT provisional
) AS ranked
WHERE posicion_precio <= 3;

COMMIT;
