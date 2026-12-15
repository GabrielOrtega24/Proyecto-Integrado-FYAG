import os
from decimal import Decimal
from pathlib import Path
from unittest import TestCase, skipUnless
from uuid import uuid4

from psycopg import connect, sql

from .confirmacion import confirmar_compra


SQL_DIR = Path(__file__).resolve().parents[2] / "database"
TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class ConfirmacionCompraTests(TestCase):
    def setUp(self):
        self.conexion = connect(TEST_DATABASE_URL, autocommit=True)
        self.addCleanup(self.conexion.close)
        esquema = sql.Identifier(f"prueba_compras_{uuid4().hex}")
        self.conexion.execute(sql.SQL("CREATE SCHEMA {}").format(esquema))
        self.addCleanup(
            self.conexion.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(esquema)
        )
        self.conexion.execute(sql.SQL("SET search_path TO {}, public").format(esquema))
        for archivo in (
            "01_schema_ddl.sql", "02_seed_data.sql", "04_actualizar_historial_compras.sql"
        ):
            self.conexion.execute((SQL_DIR / archivo).read_text(encoding="utf-8"))

        self.articulo = self.conexion.execute(
            """
            INSERT INTO articulos (
                id_categoria, codigo_sku, nombre, ubicacion_bodega,
                stock_fisico, costo_promedio_pmp
            ) VALUES (1, 'PRUEBA-PMP', 'Cañería de prueba', 'Rack de prueba', 80, 4100)
            RETURNING id_articulo
            """
        ).fetchone()[0]
        self.compra = self.conexion.execute(
            """
            INSERT INTO documentos_compra (
                id_proveedor, id_usuario_creador, tipo_doc, folio_documento, fecha_emision
            ) VALUES (1, 3, 'FACTURA', 'PRUEBA-PMP', CURRENT_DATE)
            RETURNING id_documento_compra
            """
        ).fetchone()[0]
        self._agregar_linea(self.articulo)

    def _agregar_linea(self, articulo, *, cantidad=120, costo=Decimal("3847.50")):
        self.conexion.execute(
            """
            INSERT INTO lineas_compra (
                id_documento_compra, id_articulo, cantidad, precio_unitario_lista,
                costo_unitario_tasado, subtotal_linea
            ) VALUES (%s, %s, %s, 4500, %s, %s)
            """,
            (self.compra, articulo, cantidad, costo, cantidad * costo),
        )

    def _inventario_e_historial(self):
        return self.conexion.execute(
            """
            SELECT a.stock_fisico, a.costo_promedio_pmp, a.ultimo_costo_compra,
                   a.precio_lista,
                   (SELECT count(*) FROM vw_ultimos_3_precios_articulos AS h
                    WHERE h.id_articulo = a.id_articulo)
            FROM articulos AS a WHERE a.id_articulo = %s
            """,
            (self.articulo,),
        ).fetchone()

    def test_borrador_y_confirmacion_idempotente(self):
        self.assertEqual(self._inventario_e_historial(), (80, 4100, 0, 0, 0))

        self.assertTrue(confirmar_compra(self.conexion, self.compra, 2))
        self.assertFalse(confirmar_compra(self.conexion, self.compra, 2))

        self.assertEqual(
            self._inventario_e_historial(),
            (200, Decimal("3948.50"), Decimal("3847.50"), 4500, 1),
        )
        ingresos = self.conexion.execute(
            """
            SELECT tipo_movimiento, id_usuario, cantidad, saldo_stock_resultante
            FROM movimientos_cardex WHERE id_documento_compra = %s
            """,
            (self.compra,),
        ).fetchall()
        self.assertEqual(ingresos, [("INGRESO", 2, 120, 200)])
        confirmaciones = self.conexion.execute(
            """
            SELECT id_usuario FROM bitacora_auditoria
            WHERE accion = 'CONFIRMAR_COMPRA' AND id_registro_afectado = %s
            """,
            (str(self.compra),),
        ).fetchall()
        self.assertEqual(confirmaciones, [(2,)])

    def test_mismo_articulo_en_dos_lineas_conserva_la_precision_del_pmp(self):
        self.conexion.execute(
            """
            UPDATE articulos SET stock_fisico = 1, costo_promedio_pmp = 0
            WHERE id_articulo = %s
            """,
            (self.articulo,),
        )
        self.conexion.execute(
            """
            UPDATE lineas_compra SET cantidad = 1, costo_unitario_tasado = 0.01,
                subtotal_linea = 0.01
            WHERE id_documento_compra = %s
            """,
            (self.compra,),
        )
        self._agregar_linea(self.articulo, cantidad=1, costo=Decimal("0"))

        self.assertTrue(confirmar_compra(self.conexion, self.compra, 2))

        self.assertEqual(self._inventario_e_historial(), (3, 0, 0, 4500, 2))

    def test_error_en_segunda_linea_revierte_toda_la_confirmacion(self):
        articulo_inactivo = self.conexion.execute(
            """
            INSERT INTO articulos (
                id_categoria, codigo_sku, nombre, ubicacion_bodega, activo
            ) VALUES (1, 'PRUEBA-INACTIVO', 'Artículo de prueba', 'Rack de prueba', FALSE)
            RETURNING id_articulo
            """
        ).fetchone()[0]
        self._agregar_linea(articulo_inactivo)

        with self.assertRaisesRegex(ValueError, "está inactivo"):
            confirmar_compra(self.conexion, self.compra, 2)

        self.assertEqual(self._inventario_e_historial(), (80, 4100, 0, 0, 0))
        estado, ingresos = self.conexion.execute(
            """
            SELECT estado_documento,
                   (SELECT count(*) FROM movimientos_cardex AS m
                    WHERE m.id_documento_compra = d.id_documento_compra)
            FROM documentos_compra AS d
            WHERE id_documento_compra = %s
            """,
            (self.compra,),
        ).fetchone()
        self.assertEqual((estado, ingresos), ("BORRADOR", 0))

    def test_bodega_no_puede_confirmar_la_compra(self):
        with self.assertRaises(PermissionError):
            confirmar_compra(self.conexion, self.compra, 3)

        self.assertEqual(self._inventario_e_historial(), (80, 4100, 0, 0, 0))

    def test_actualizacion_conserva_precios_provisionales_fuera_de_la_vista(self):
        self.conexion.execute("DROP VIEW vw_ultimos_3_precios_articulos")
        self.conexion.execute("ALTER TABLE historial_precios_compra DROP COLUMN provisional")
        self.conexion.execute(
            """
            INSERT INTO historial_precios_compra (
                id_articulo, id_documento_compra, costo_unitario_tasado,
                precio_lista_referencia, fecha_actualizacion
            ) VALUES (%s, 3, 3100, 4200, NOW() - INTERVAL '1 day')
            """,
            (self.articulo,),
        )
        self.conexion.execute(
            """
            WITH precio_borrador AS (
                INSERT INTO historial_precios_compra (
                    id_articulo, id_documento_compra, costo_unitario_tasado,
                    precio_lista_referencia
                ) VALUES (%s, %s, 3000, 4000)
                RETURNING id_articulo, fecha_actualizacion
            )
            UPDATE articulos AS a
            SET ultimo_costo_compra = 3000, precio_lista = 4000,
                fecha_ultima_actualizacion_precio = p.fecha_actualizacion
            FROM precio_borrador AS p WHERE a.id_articulo = p.id_articulo
            """,
            (self.articulo, self.compra),
        )
        actualizacion = SQL_DIR / "04_actualizar_historial_compras.sql"
        script = actualizacion.read_text(encoding="utf-8")
        self.conexion.execute(script)
        self.conexion.execute(script)

        self.assertEqual(self._inventario_e_historial(), (80, 4100, 3100, 4200, 1))
        self.assertTrue(confirmar_compra(self.conexion, self.compra, 2))
        precios = self.conexion.execute(
            """
            SELECT costo_unitario_tasado, provisional
            FROM historial_precios_compra
            WHERE id_documento_compra = %s
            ORDER BY id_historial_precio
            """,
            (self.compra,),
        ).fetchall()
        self.assertEqual(precios, [(3000, True), (Decimal("3847.50"), False)])
        self.assertEqual(self._inventario_e_historial()[-1], 2)
