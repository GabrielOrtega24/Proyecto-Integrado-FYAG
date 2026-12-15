-- Vincula las guías de despacho completas a la factura que las concilia.
-- Aplicar después de 04_actualizar_historial_compras.sql. No cambia los ingresos existentes.
BEGIN;

CREATE TABLE IF NOT EXISTS facturas_guias_compra (
    id_factura      INTEGER NOT NULL REFERENCES documentos_compra(id_documento_compra)
                        ON DELETE RESTRICT ON UPDATE CASCADE,
    id_guia         INTEGER NOT NULL REFERENCES documentos_compra(id_documento_compra)
                        ON DELETE RESTRICT ON UPDATE CASCADE,
    conciliada_en   TIMESTAMPTZ,
    PRIMARY KEY (id_factura, id_guia),
    CHECK (id_factura <> id_guia)
);

-- Varias facturas en borrador pueden citar una guía. Solo una puede conciliarla.
CREATE UNIQUE INDEX IF NOT EXISTS uq_facturas_guias_compra_guia_conciliada
    ON facturas_guias_compra (id_guia) WHERE conciliada_en IS NOT NULL;

COMMIT;
