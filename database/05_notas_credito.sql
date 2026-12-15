-- RN-13. Aplicar después de 04. Conserva las reversas históricas ya contabilizadas.
BEGIN;

CREATE TABLE IF NOT EXISTS ingresos_linea_compra (
    id_linea_compra INTEGER PRIMARY KEY REFERENCES lineas_compra(id_linea_compra),
    id_movimiento BIGINT NOT NULL UNIQUE REFERENCES movimientos_cardex(id_movimiento)
);

CREATE TABLE IF NOT EXISTS devoluciones_nota_credito (
    id_linea_credito INTEGER PRIMARY KEY REFERENCES lineas_compra(id_linea_compra),
    id_linea_factura INTEGER NOT NULL REFERENCES ingresos_linea_compra(id_linea_compra),
    id_movimiento_reversa BIGINT UNIQUE REFERENCES movimientos_cardex(id_movimiento),
    CHECK (id_linea_credito <> id_linea_factura)
);

CREATE INDEX IF NOT EXISTS idx_devolucion_nc_linea_factura
    ON devoluciones_nota_credito (id_linea_factura);

ALTER TABLE documentos_compra
    ADD COLUMN IF NOT EXISTS id_confirmador_nc INTEGER REFERENCES usuarios(id_usuario),
    ADD COLUMN IF NOT EXISTS fecha_confirmacion_nc TIMESTAMPTZ;

-- La relación solo se rellena cuando el ingreso y la línea tienen una coincidencia única.
WITH candidatos AS (
    SELECT l.id_linea_compra, m.id_movimiento,
           count(*) OVER (PARTITION BY l.id_linea_compra) AS por_linea,
           count(*) OVER (PARTITION BY m.id_movimiento) AS por_ingreso
    FROM lineas_compra AS l
    JOIN documentos_compra AS d USING (id_documento_compra)
    JOIN movimientos_cardex AS m ON m.id_documento_compra = d.id_documento_compra
        AND m.id_articulo = l.id_articulo AND m.cantidad = l.cantidad
    WHERE d.tipo_doc = 'FACTURA' AND d.estado_documento = 'CONFIRMADO'
      AND m.tipo_movimiento = 'INGRESO'
)
INSERT INTO ingresos_linea_compra (id_linea_compra, id_movimiento)
SELECT id_linea_compra, id_movimiento FROM candidatos
WHERE por_linea = 1 AND por_ingreso = 1
ON CONFLICT DO NOTHING;

-- Vincula devoluciones históricas inequívocas sin rehacer movimientos ni cambiar sus saldos.
WITH candidatos AS (
    SELECT lc.id_linea_compra AS id_linea_credito, lf.id_linea_compra AS id_linea_factura,
           m.id_movimiento AS id_movimiento_reversa,
           count(*) OVER (PARTITION BY lc.id_linea_compra) AS por_linea,
           count(*) OVER (PARTITION BY m.id_movimiento) AS por_reversa
    FROM documentos_compra AS n
    JOIN lineas_compra AS lc ON lc.id_documento_compra = n.id_documento_compra
    JOIN lineas_compra AS lf ON lf.id_documento_compra = n.id_documento_referencia
        AND lf.id_articulo = lc.id_articulo AND lf.costo_unitario_tasado = lc.costo_unitario_tasado
    JOIN movimientos_cardex AS m ON m.id_documento_compra = n.id_documento_compra
        AND m.id_articulo = lc.id_articulo AND m.cantidad = -lc.cantidad
    WHERE n.tipo_doc = 'NOTA_CREDITO' AND n.estado_documento = 'CONFIRMADO'
      AND n.reversa_nc_aplicada AND m.tipo_movimiento = 'REVERSA'
)
INSERT INTO devoluciones_nota_credito (id_linea_credito, id_linea_factura, id_movimiento_reversa)
SELECT c.id_linea_credito, c.id_linea_factura, c.id_movimiento_reversa
FROM candidatos AS c
JOIN ingresos_linea_compra AS i ON i.id_linea_compra = c.id_linea_factura
WHERE c.por_linea = 1 AND c.por_reversa = 1
ON CONFLICT DO NOTHING;

DROP TRIGGER IF EXISTS trg_aplicar_nota_credito ON documentos_compra;
DROP FUNCTION IF EXISTS fn_procesar_nota_credito();

-- El servicio transaccional registra primero compensaciones y auditoría, luego confirma.
CREATE OR REPLACE FUNCTION fn_validar_estado_nota_credito()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.tipo_doc = 'NOTA_CREDITO' AND OLD.estado_documento = 'CONFIRMADO' THEN
            IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'Una nota de crédito confirmada es inmutable.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END IF;
        IF NEW.tipo_doc <> OLD.tipo_doc THEN
            RAISE EXCEPTION 'Una nota de crédito conserva su tipo de documento.'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.tipo_doc = 'NOTA_CREDITO' AND TG_OP = 'INSERT'
       AND NEW.estado_documento <> 'BORRADOR' THEN
        RAISE EXCEPTION 'Una nota de crédito debe crearse en borrador.'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.reversa_nc_aplicada IS DISTINCT FROM (NEW.estado_documento = 'CONFIRMADO') THEN
        RAISE EXCEPTION 'El indicador de reversa debe coincidir con la confirmación de la nota.'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.estado_documento = 'CONFIRMADO' AND (
        OLD.estado_documento <> 'BORRADOR'
        OR NEW.id_documento_referencia IS NULL
        OR NEW.id_confirmador_nc IS NULL
        OR NEW.fecha_confirmacion_nc IS NULL
        OR NOT EXISTS (
            SELECT 1 FROM lineas_compra WHERE id_documento_compra = NEW.id_documento_compra
        )
        OR EXISTS (
            SELECT 1 FROM lineas_compra AS l
            LEFT JOIN devoluciones_nota_credito AS d ON d.id_linea_credito = l.id_linea_compra
            LEFT JOIN documentos_compra AS f ON f.id_documento_compra = NEW.id_documento_referencia
                AND f.tipo_doc = 'FACTURA' AND f.estado_documento = 'CONFIRMADO'
                AND f.id_proveedor = NEW.id_proveedor
            LEFT JOIN lineas_compra AS lf ON lf.id_linea_compra = d.id_linea_factura
                AND lf.id_documento_compra = f.id_documento_compra
                AND lf.id_articulo = l.id_articulo AND lf.cantidad >= l.cantidad
                AND lf.costo_unitario_tasado = l.costo_unitario_tasado
            LEFT JOIN ingresos_linea_compra AS i ON i.id_linea_compra = lf.id_linea_compra
            LEFT JOIN movimientos_cardex AS ingreso ON ingreso.id_movimiento = i.id_movimiento
                AND ingreso.id_documento_compra = f.id_documento_compra AND ingreso.tipo_movimiento = 'INGRESO'
                AND ingreso.id_articulo = lf.id_articulo AND ingreso.cantidad = lf.cantidad
            LEFT JOIN movimientos_cardex AS m ON m.id_movimiento = d.id_movimiento_reversa
                AND m.id_documento_compra = NEW.id_documento_compra
                AND m.id_usuario = NEW.id_confirmador_nc
                AND m.id_articulo = l.id_articulo AND m.cantidad = -l.cantidad
                AND m.tipo_movimiento = 'REVERSA'
            WHERE l.id_documento_compra = NEW.id_documento_compra
              AND (m.id_movimiento IS NULL OR ingreso.id_movimiento IS NULL)
        )
    ) THEN
        RAISE EXCEPTION 'Faltan las compensaciones trazables para confirmar la nota de crédito.'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validar_alta_nota_credito ON documentos_compra;
CREATE TRIGGER trg_validar_alta_nota_credito BEFORE INSERT ON documentos_compra
    FOR EACH ROW WHEN (NEW.tipo_doc = 'NOTA_CREDITO')
    EXECUTE FUNCTION fn_validar_estado_nota_credito();

DROP TRIGGER IF EXISTS trg_validar_cambio_nota_credito ON documentos_compra;
CREATE TRIGGER trg_validar_cambio_nota_credito BEFORE UPDATE ON documentos_compra
    FOR EACH ROW WHEN (OLD.tipo_doc = 'NOTA_CREDITO' OR NEW.tipo_doc = 'NOTA_CREDITO')
    EXECUTE FUNCTION fn_validar_estado_nota_credito();

COMMIT;
