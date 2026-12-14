-- =============================================================================
-- 09 - Requerimientos de terreno (levantamiento) → cotización
-- =============================================================================
-- El técnico detecta una necesidad en terreno y la registra; Administración o
-- Finanzas la convierte en un presupuesto (`presupuestos`) o la rechaza.
--
-- Idempotente. Ejecutar ANTES de desplegar el código que usa la tabla.
-- =============================================================================

CREATE TABLE IF NOT EXISTS requerimientos_terreno (
    id_requerimiento        SERIAL PRIMARY KEY,
    id_cliente              INTEGER      NOT NULL REFERENCES clientes (id_cliente),
    id_obra                 INTEGER      NULL     REFERENCES obras (id_obra),
    id_usuario_solicitante  INTEGER      NOT NULL REFERENCES usuarios (id_usuario),
    titulo                  VARCHAR(120) NOT NULL,
    descripcion             TEXT         NOT NULL,
    prioridad               VARCHAR(10)  NOT NULL DEFAULT 'MEDIA'
                            CHECK (prioridad IN ('BAJA', 'MEDIA', 'ALTA')),
    monto_estimado          NUMERIC(14,2) NULL CHECK (monto_estimado IS NULL OR monto_estimado >= 0),
    estado                  VARCHAR(20)  NOT NULL DEFAULT 'PENDIENTE'
                            CHECK (estado IN ('PENDIENTE', 'COTIZADO', 'RECHAZADO')),
    id_presupuesto          INTEGER      NULL UNIQUE REFERENCES presupuestos (id_presupuesto),
    id_usuario_resolucion   INTEGER      NULL     REFERENCES usuarios (id_usuario),
    fecha_resolucion        TIMESTAMPTZ  NULL,
    motivo_resolucion       VARCHAR(200) NULL,
    creado_en               TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_requerimientos_estado
    ON requerimientos_terreno (estado);

CREATE INDEX IF NOT EXISTS idx_requerimientos_solicitante
    ON requerimientos_terreno (id_usuario_solicitante);

CREATE INDEX IF NOT EXISTS idx_requerimientos_obra
    ON requerimientos_terreno (id_obra);

-- Verificación.
SELECT estado, count(*) AS total
  FROM requerimientos_terreno
 GROUP BY estado;
