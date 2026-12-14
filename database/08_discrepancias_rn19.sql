-- =============================================================================
-- 08 - Resolución de discrepancias de stock desde terreno (RN-19)
-- =============================================================================
-- Hasta ahora una discrepancia offline (consumo reportado sin stock suficiente)
-- quedaba registrada con `alerta_discrepancia_stock = TRUE` y nadie podía
-- cerrarla. Este parche agrega el estado de resolución para que Bodega decida
-- si el consumo existió (se registra contra stock e imputa a la obra) o si el
-- reporte era incorrecto (se rechaza sin tocar el inventario).
--
-- Solo las discrepancias tienen estado: un consumo normal (con stock
-- disponible) queda en NULL porque no hay nada que resolver.
--
-- Idempotente: se puede ejecutar varias veces.
-- Ejecutar ANTES de desplegar el código que usa estas columnas.
-- =============================================================================

ALTER TABLE consumos_material
    ADD COLUMN IF NOT EXISTS estado_discrepancia      VARCHAR(20) NULL,
    ADD COLUMN IF NOT EXISTS id_movimiento_resolucion BIGINT      NULL,
    ADD COLUMN IF NOT EXISTS id_usuario_resolucion    INTEGER     NULL,
    ADD COLUMN IF NOT EXISTS fecha_resolucion         TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS motivo_resolucion        VARCHAR(200) NULL;

-- Bases donde 08 ya corrió con el default viejo ('PENDIENTE' NOT NULL).
ALTER TABLE consumos_material
    ALTER COLUMN estado_discrepancia DROP DEFAULT,
    ALTER COLUMN estado_discrepancia DROP NOT NULL;

UPDATE consumos_material
   SET estado_discrepancia = 'PENDIENTE'
 WHERE alerta_discrepancia_stock = TRUE
   AND estado_discrepancia IS NULL;

UPDATE consumos_material
   SET estado_discrepancia = NULL
 WHERE alerta_discrepancia_stock = FALSE
   AND estado_discrepancia IS NOT NULL;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_consumos_estado_discrepancia'
    ) THEN
        ALTER TABLE consumos_material DROP CONSTRAINT chk_consumos_estado_discrepancia;
    END IF;

    ALTER TABLE consumos_material
        ADD CONSTRAINT chk_consumos_estado_discrepancia
        CHECK (
            estado_discrepancia IS NULL
            OR estado_discrepancia IN ('PENDIENTE', 'REGULARIZADA', 'RECHAZADA')
        );

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_consumos_movimiento_resolucion'
    ) THEN
        ALTER TABLE consumos_material
            ADD CONSTRAINT fk_consumos_movimiento_resolucion
            FOREIGN KEY (id_movimiento_resolucion)
            REFERENCES movimientos_cardex (id_movimiento);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_consumos_usuario_resolucion'
    ) THEN
        ALTER TABLE consumos_material
            ADD CONSTRAINT fk_consumos_usuario_resolucion
            FOREIGN KEY (id_usuario_resolucion)
            REFERENCES usuarios (id_usuario);
    END IF;
END $$;

-- Un movimiento de cardex no puede regularizar dos discrepancias distintas.
CREATE UNIQUE INDEX IF NOT EXISTS uq_consumos_movimiento_resolucion
    ON consumos_material (id_movimiento_resolucion)
    WHERE id_movimiento_resolucion IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_consumos_estado_discrepancia
    ON consumos_material (estado_discrepancia)
    WHERE alerta_discrepancia_stock = TRUE;

-- Verificación: toda discrepancia debe tener un estado utilizable y ningún
-- consumo normal debe conservar estado de discrepancia.
SELECT estado_discrepancia, count(*) AS total
  FROM consumos_material
 WHERE alerta_discrepancia_stock = TRUE
 GROUP BY estado_discrepancia;

SELECT count(*) AS consumos_normales_con_estado
  FROM consumos_material
 WHERE alerta_discrepancia_stock = FALSE
   AND estado_discrepancia IS NOT NULL;
