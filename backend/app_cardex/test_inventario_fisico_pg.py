import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest import TestCase, skipUnless
from uuid import uuid4

from django.db import connection
from django.urls import reverse
from psycopg import sql
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Usuario
from app_auth.permissions import ROL_BODEGA

from .models import DetalleInventario


TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")
SQL_DIR = Path(__file__).resolve().parents[2] / "database"


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class CuadraturaConcurrenteTests(TestCase):
    def setUp(self):
        if connection.vendor != "postgresql" or os.environ.get("DATABASE_URL") != TEST_DATABASE_URL:
            self.skipTest("Usa la base PostgreSQL de pruebas como DATABASE_URL.")

        self.esquema = f"prueba_cuadratura_{uuid4().hex}"
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            self.search_path_anterior = cursor.fetchone()[0]
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.esquema)))
        self.addCleanup(self.eliminar_esquema)
        self.usar_esquema()
        with connection.cursor() as cursor:
            for nombre in ("01_schema_ddl.sql", "02_seed_data.sql", "04_actualizar_historial_compras.sql"):
                cursor.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))

    def usar_esquema(self):
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("SET search_path TO {}, public").format(sql.Identifier(self.esquema))
            )

    def eliminar_esquema(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (self.search_path_anterior,))
            cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.esquema)))

    @staticmethod
    def cliente_bodega():
        usuario = Usuario.objects.get(rol__nombre_rol=ROL_BODEGA)
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)
        return cliente

    def test_reenvios_concurrentes_registran_y_cierran_una_vez(self):
        def procesar_envio(metodo, url, datos, inicio):
            try:
                self.usar_esquema()
                envio = getattr(self.cliente_bodega(), metodo)
                inicio.wait(timeout=10)
                respuesta = envio(url, datos)
                return respuesta.status_code, respuesta.data
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as grupo:
            inicio = Barrier(2)
            aperturas = [
                grupo.submit(procesar_envio, "post", reverse("inventario-fisico-lista"), {}, inicio)
                for _ in range(2)
            ]
            primera, segunda = (resultado.result(timeout=20) for resultado in aperturas)
            self.assertEqual(sorted((primera[0], segunda[0])), [200, 201])
            self.assertEqual(primera[1], segunda[1])
            inventario_id = primera[1]["id_inventario"]
            conteo = reverse("inventario-fisico-conteo", args=[inventario_id, 2])
            cierre = reverse("inventario-fisico-cierre", args=[inventario_id])

            for metodo, url, datos in (
                ("put", conteo, {"stock_fisico_contado": "2.50"}),
                ("post", cierre, {}),
            ):
                inicio = Barrier(2)
                resultados = [
                    grupo.submit(procesar_envio, metodo, url, datos, inicio)
                    for _ in range(2)
                ]
                primero, segundo = (resultado.result(timeout=20) for resultado in resultados)
                self.assertEqual(primero, segundo)
                self.assertEqual(primero[0], 200)

        self.assertEqual(DetalleInventario.objects.filter(inventario_id=inventario_id).count(), 1)
        for accion in ("ABRIR_INVENTARIO", "REGISTRAR_CONTEO", "CERRAR_INVENTARIO"):
            self.assertEqual(BitacoraAuditoria.objects.filter(accion=accion).count(), 1)
