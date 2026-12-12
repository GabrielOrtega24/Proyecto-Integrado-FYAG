-- Planificación de obra: fecha de inicio y fecha estimada de término.
-- Aplicar sobre una base existente después de 06_conciliar_guias.sql.
-- Idempotente: las obras ya cargadas quedan con ambas fechas en NULL hasta que
-- se planifiquen desde la ficha (PATCH /api/v1/works/<id>/).
BEGIN;

ALTER TABLE obras
    ADD COLUMN IF NOT EXISTS fecha_inicio DATE,
    ADD COLUMN IF NOT EXISTS fecha_estimada_termino DATE;

-- Coherencia de la planificación: el término no puede ser anterior al inicio.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'obras'::regclass
          AND conname = 'chk_obras_fechas_coherentes'
    ) THEN
        ALTER TABLE obras
            ADD CONSTRAINT chk_obras_fechas_coherentes CHECK (
                fecha_inicio IS NULL
                OR fecha_estimada_termino IS NULL
                OR fecha_estimada_termino >= fecha_inicio
            );
    END IF;
END;
$$;

COMMIT;

-- Opcional: planificar las obras de demostración ya existentes para que la ficha
-- muestre fechas reales. Descomentar y ajustar los códigos si corresponde.
-- UPDATE obras
-- SET fecha_inicio = CURRENT_DATE - 20, fecha_estimada_termino = CURRENT_DATE + 25
-- WHERE codigo_obra = 'OB-2026-038';
-- UPDATE obras
-- SET fecha_inicio = CURRENT_DATE - 8, fecha_estimada_termino = CURRENT_DATE + 40
-- WHERE codigo_obra = 'OB-2026-039';
-- UPDATE obras
-- SET fecha_inicio = CURRENT_DATE - 40, fecha_estimada_termino = CURRENT_DATE - 25
-- WHERE codigo_obra = 'OB-2026-032';
