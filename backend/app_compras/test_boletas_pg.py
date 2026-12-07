import os
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from unittest import TestCase, skipUnless
from uuid import uuid4

from django.db import connection
from django.urls import reverse
from psycopg import sql
from rest_framework.test import APIClient

from app_auth.models import Usuario
from app_auth.permissions import ROL_BODEGA, ROL_FINANZAS


TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")
SQL_DIR = Path(__file__).resolve().parents[2] / "database"


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class BoletasCompraTests(TestCase):
    def setUp(self):
        if connection.vendor != "postgresql" or os.environ.get("DATABASE_URL") != TEST_DATABASE_URL:
            self.skipTest("Usa la base PostgreSQL de pruebas como DATABASE_URL.")

        esquema = sql.Identifier(f"prueba_boletas_{uuid4().hex}")
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            ruta_anterior = cursor.fetchone()[0]
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(esquema))
        self.addCleanup(self.eliminar_esquema, esquema, ruta_anterior)

        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("SET search_path TO {}, public").format(esquema))
            for nombre in ("01_schema_ddl.sql", "02_seed_data.sql", "04_actualizar_historial_compras.sql"):
                cursor.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))

        self.cliente = APIClient()
        self.finanzas = Usuario.objects.get(rol__nombre_rol=ROL_FINANZAS)
        self.bodega = Usuario.objects.get(rol__nombre_rol=ROL_BODEGA)
        self.cliente.force_authenticate(user=self.bodega)
        self.documentos = reverse("compras-documentos")
        self.datos = {
            "id_proveedor": 1, "folio_documento": "PRUEBA-BOLETA",
            "fecha_emision": "2026-12-07",
            "lineas": [{"id_articulo": 2, "cantidad": "2.00", "precio_unitario_lista": "900.00"}],
        }

    @staticmethod
    def eliminar_esquema(esquema, ruta_anterior):
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (ruta_anterior,))
            cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(esquema))

    @staticmethod
    def leer_inventario():
        with connection.cursor() as cursor:
            cursor.execute("SELECT stock_fisico, costo_promedio_pmp FROM articulos WHERE id_articulo = 2")
            return cursor.fetchone()

    @staticmethod
    def contabilizacion(id_documento):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    (SELECT count(*) FROM movimientos_cardex
                     WHERE id_documento_compra = %s AND tipo_movimiento = 'INGRESO'),
                    (SELECT count(*) FROM historial_precios_compra
                     WHERE id_documento_compra = %s AND NOT provisional),
                    (SELECT count(*) FROM bitacora_auditoria
                     WHERE entidad_afectada = 'documentos_compra'
                       AND id_registro_afectado = %s AND accion = 'CONFIRMAR_COMPRA')
                """,
                (id_documento, id_documento, str(id_documento)),
            )
            return cursor.fetchone()

    def test_confirma_boleta_afecta_una_sola_vez(self):
        stock_anterior, pmp_anterior = self.leer_inventario()
        borrador = self.cliente.post(self.documentos, {**self.datos, "tipo_doc": "BOLETA"}, format="json")
        self.assertEqual(borrador.status_code, 201)
        self.assertEqual(borrador.data["tipo_doc"], "BOLETA")
        self.assertEqual(borrador.data["estado_documento"], "BORRADOR")
        self.assertEqual(borrador.data["monto_neto_final"], "1800.00")
        self.assertEqual(borrador.data["monto_iva_total"], "342.00")
        self.assertEqual(borrador.data["monto_total"], "2142.00")

        documento_id = borrador.data["id_documento_compra"]
        confirmar = reverse("compras-confirmar-documento", args=[documento_id])
        self.assertEqual(self.leer_inventario(), (stock_anterior, pmp_anterior))
        self.assertEqual(self.contabilizacion(documento_id), (0, 0, 0))
        self.assertEqual(self.cliente.post(confirmar).status_code, 403)

        self.cliente.force_authenticate(user=self.finanzas)
        aplicada = self.cliente.post(confirmar)
        self.assertEqual(aplicada.status_code, 200)
        self.assertTrue(aplicada.data["aplicada"])
        reintento = self.cliente.post(confirmar)
        self.assertEqual(reintento.status_code, 200)
        self.assertFalse(reintento.data["aplicada"])

        stock_esperado = stock_anterior + Decimal("2")
        pmp_esperado = ((stock_anterior * pmp_anterior + Decimal("1800")) / stock_esperado).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        self.assertEqual(self.leer_inventario(), (stock_esperado, pmp_esperado))
        self.assertEqual(self.contabilizacion(documento_id), (1, 1, 1))

    def test_conserva_facturas_por_defecto_y_lista_boletas_por_separado(self):
        factura = self.cliente.post(self.documentos, self.datos, format="json")
        self.assertEqual(factura.status_code, 201)
        self.assertEqual(factura.data["tipo_doc"], "FACTURA")

        self.cliente.force_authenticate(user=self.finanzas)
        datos_boleta = {**self.datos, "tipo_doc": "BOLETA"}
        boleta = self.cliente.post(self.documentos, datos_boleta, format="json")
        self.assertEqual(boleta.status_code, 201)
        self.assertEqual(self.cliente.post(self.documentos, datos_boleta, format="json").status_code, 409)
        facturas = self.cliente.get(self.documentos)
        self.assertEqual(facturas.status_code, 200)
        self.assertTrue(all(compra["tipo_doc"] == "FACTURA" for compra in facturas.data))
        self.assertIn(factura.data["id_documento_compra"], [compra["id_documento_compra"] for compra in facturas.data])
        boletas = self.cliente.get(self.documentos, {"tipo_doc": "BOLETA"})
        self.assertEqual(boletas.status_code, 200)
        self.assertEqual([compra["id_documento_compra"] for compra in boletas.data], [boleta.data["id_documento_compra"]])

        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.get(self.documentos, {"tipo_doc": "BOLETA"}).data, [])
        self.assertEqual(
            self.cliente.get(self.documentos, {"tipo_doc": "NOTA_CREDITO"}).status_code, 400
        )
        self.assertEqual(
            self.cliente.post(
                self.documentos, {**self.datos, "tipo_doc": "NOTA_CREDITO"}, format="json",
            ).status_code,
            400,
        )
