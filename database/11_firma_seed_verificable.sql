-- =============================================================================
-- 11 - Firma del seed verificable para el comprobante CU-12
-- =============================================================================
-- La hoja 1 del seed (OB-2026-038) declara una FIRMA_PNG con URI S3 y hash
-- ficticios, sin archivo real: `GET /field/sheets/1/receipt/` respondía 400 y
-- en la demo no se podía descargar el comprobante de la única hoja firmada.
-- Este parche apunta la evidencia a la firma de ejemplo incluida con el
-- backend (app_terreno/seed_assets/firma_cliente.png) y graba su SHA-256 y
-- peso reales. El endpoint sigue validando formato y hash; no se debilita la
-- verificación de integridad.
--
-- Idempotente: solo actualiza la fila sintética original (hash ficticio).
-- Ejecutar en bases existentes; las instalaciones nuevas ya traen el seed
-- corregido en 02_seed_data.sql.
-- =============================================================================

UPDATE evidencias
   SET s3_object_key_uri       = 'obras/2026/OB-2026-038/firma_cliente.png',
       hash_sha256_integridad  = 'f6368b6881d419d9f07d768b30f63c647d1cf75982a84116dfd9c1e6e0d293e9',
       peso_kb                 = 3
 WHERE id_hoja_servicio = 1
   AND tipo_evidencia = 'FIRMA_PNG'
   AND hash_sha256_integridad = '9f8e7d6c5b4a3210fedcba98765432100123456789abcdef0123456789abcdef';
