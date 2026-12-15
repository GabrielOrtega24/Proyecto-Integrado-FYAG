import os
from pathlib import Path
from unittest import TestCase, skipUnless
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken


SQL_DIR = Path(__file__).resolve().parents[2] / "database"
TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class HistorialPreciosArticuloTests(TestCase):
    def setUp(self):
        if (
            connection.vendor != "postgresql"
            or os.environ.get("DATABASE_URL") != TEST_DATABASE_URL
        ):
            self.skipTest("Usa la base PostgreSQL de pruebas como DATABASE_URL.")

        self.enterContext(override_settings(ROOT_URLCONF="app_compras.urls"))
        self.esquema = f"prueba_historial_{uuid4().hex}"
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            self.search_path_anterior = cursor.fetchone()[0]
            cursor.execute(f'CREATE SCHEMA "{self.esquema}"')
            self.addCleanup(self._eliminar_esquema)
            cursor.execute(f'SET search_path TO "{self.esquema}", public')
            for nombre in ("01_schema_ddl.sql", "02_seed_data.sql"):
                cursor.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))

        self.cliente = APIClient()
        self.url = "/articulos/2/historial-precios/"

    def _eliminar_esquema(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('search_path', %s, false)",
                (self.search_path_anterior,),
            )
            cursor.execute(f'DROP SCHEMA "{self.esquema}" CASCADE')

    def _autenticar(self, id_usuario):
        usuario = get_user_model().objects.get(pk=id_usuario)
        token = AccessToken.for_user(usuario)
        self.cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def _registrar_precio(self, numero, *, estado="CONFIRMADO", dia, articulo=2):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                WITH documento AS (
                    INSERT INTO documentos_compra (
                        id_proveedor, id_usuario_creador, tipo_doc, folio_documento,
                        fecha_emision, estado_documento
                    ) VALUES (1, 2, 'FACTURA', %s, CURRENT_DATE, %s)
                    RETURNING id_documento_compra
                )
                INSERT INTO historial_precios_compra (
                    id_articulo, id_documento_compra, costo_unitario_tasado,
                    precio_lista_referencia, fecha_actualizacion
                )
                SELECT %s, id_documento_compra, %s, %s, TIMESTAMPTZ '2026-11-01 00:00+00'
                    + %s * INTERVAL '1 day'
                FROM documento
                RETURNING id_historial_precio
                """,
                (f"PRUEBA-{numero}", estado, articulo, numero * 100, numero * 125, dia),
            )
            return cursor.fetchone()[0]

    def test_devuelve_tres_confirmados_por_fecha_y_desempata_por_id(self):
        self._registrar_precio(1, dia=1)
        self._registrar_precio(2, dia=2)
        self._registrar_precio(3, dia=3)
        self._registrar_precio(4, dia=3)
        self._registrar_precio(5, estado="BORRADOR", dia=5)
        self._registrar_precio(6, estado="ANULADO", dia=6)
        self._registrar_precio(7, dia=7, articulo=3)
        self._autenticar(2)

        respuesta = self.cliente.get(self.url)

        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        precios = respuesta.json()
        self.assertEqual(
            [precio["folio_documento"] for precio in precios],
            ["PRUEBA-4", "PRUEBA-3", "PRUEBA-2"],
        )
        self.assertEqual(precios[0]["costo_unitario_tasado"], "400.00")

    def test_excluye_registros_provisionales_del_esquema_actualizado(self):
        self._registrar_precio(1, dia=1)
        provisional = self._registrar_precio(2, dia=2)
        with connection.cursor() as cursor:
            cursor.execute(
                "ALTER TABLE historial_precios_compra "
                "ADD COLUMN IF NOT EXISTS provisional BOOLEAN NOT NULL DEFAULT FALSE"
            )
            cursor.execute(
                "UPDATE historial_precios_compra SET provisional = TRUE "
                "WHERE id_historial_precio = %s",
                (provisional,),
            )
        self._autenticar(1)

        respuesta = self.cliente.get(self.url)

        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(
            [precio["folio_documento"] for precio in respuesta.json()],
            ["PRUEBA-1"],
        )

    def test_restringe_precios_al_personal_autorizado(self):
        self.assertEqual(self.cliente.get(self.url).status_code, 401)

        self._autenticar(5)
        self.assertEqual(self.cliente.get(self.url).status_code, 403)

    def test_distingue_articulo_sin_historial_de_articulo_inexistente(self):
        self._autenticar(2)

        respuesta = self.cliente.get(self.url)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json(), [])
        inexistente = self.cliente.get("/articulos/999999/historial-precios/")
        self.assertEqual(inexistente.status_code, 404)
