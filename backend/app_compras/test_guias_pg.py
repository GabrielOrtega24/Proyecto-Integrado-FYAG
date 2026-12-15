import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from unittest import TestCase, skipUnless
from uuid import uuid4

from django.db import connection
from django.urls import resolve, reverse
from psycopg import sql
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from app_auth.models import Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_FINANZAS


TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")
SQL_DIR = Path(__file__).resolve().parents[2] / "database"
SCRIPTS = (
    "01_schema_ddl.sql",
    "02_seed_data.sql",
    "04_actualizar_historial_compras.sql",
    "06_conciliar_guias.sql",
)


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class GuiasDespachoTests(TestCase):
    def setUp(self):
        if connection.vendor != "postgresql" or os.environ.get("DATABASE_URL") != TEST_DATABASE_URL:
            self.skipTest("Usa la base PostgreSQL de pruebas como DATABASE_URL.")

        self.esquema = sql.Identifier(f"prueba_guias_{uuid4().hex}")
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            ruta_anterior = cursor.fetchone()[0]
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(self.esquema))
        self.addCleanup(self.eliminar_esquema, ruta_anterior)

        with connection.cursor() as cursor:
            self.usar_esquema(cursor)
            for nombre in SCRIPTS:
                cursor.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))

        self.cliente = APIClient()
        self.finanzas = Usuario.objects.select_related("rol").get(rol__nombre_rol=ROL_FINANZAS)
        self.bodega = Usuario.objects.select_related("rol").get(rol__nombre_rol=ROL_BODEGA)
        self.cliente.force_authenticate(user=self.finanzas)
        self.documentos = reverse("compras-documentos")

    def usar_esquema(self, cursor):
        cursor.execute(sql.SQL("SET search_path TO {}, public").format(self.esquema))

    def eliminar_esquema(self, ruta_anterior):
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (ruta_anterior,))
            cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(self.esquema))

    def crear_documento(
        self, folio, *, tipo_doc="GUIA_DESPACHO", cantidad="2.00",
        costo="900.00", id_proveedor=1, ids_guias=None,
    ):
        datos = {
            "tipo_doc": tipo_doc,
            "id_proveedor": id_proveedor,
            "folio_documento": folio,
            "fecha_emision": "2026-12-07",
            "lineas": [{
                "id_articulo": 2, "cantidad": cantidad, "precio_unitario_lista": costo,
            }],
        }
        if ids_guias is not None:
            datos["ids_guias"] = ids_guias
        return self.cliente.post(self.documentos, datos, format="json")

    def crear_guia(self, folio, **datos):
        respuesta = self.crear_documento(folio, **datos)
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["estado_documento"], "BORRADOR")
        self.assertEqual(respuesta.data["tipo_doc"], "GUIA_DESPACHO")
        return respuesta.data["id_documento_compra"]

    def confirmar(self, id_documento):
        return self.cliente.post(reverse("compras-confirmar-documento", args=[id_documento]))

    def confirmar_una_vez(self, id_documento):
        respuesta = self.confirmar(id_documento)
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertTrue(respuesta.data["aplicada"])

    @staticmethod
    def leer_inventario():
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT stock_fisico, costo_promedio_pmp, ultimo_costo_compra, precio_lista
                FROM articulos WHERE id_articulo = 2
                """
            )
            return cursor.fetchone()

    @staticmethod
    def contar_movimientos_e_historial(id_documento):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    (SELECT count(*) FROM movimientos_cardex WHERE id_documento_compra = %s),
                    (SELECT count(*) FROM historial_precios_compra WHERE id_documento_compra = %s)
                """,
                (id_documento, id_documento),
            )
            return cursor.fetchone()

    def test_factura_concilia_varias_guias_completas_sin_duplicar_el_ingreso(self):
        inventario_anterior = self.leer_inventario()
        self.cliente.force_authenticate(user=self.bodega)
        primera = self.crear_guia("GUIA-PRUEBA-UNO")
        segunda = self.crear_guia("GUIA-PRUEBA-DOS", cantidad="3.00")

        self.assertEqual(self.leer_inventario(), inventario_anterior)
        for id_guia in (primera, segunda):
            self.assertEqual(self.contar_movimientos_e_historial(id_guia), (0, 0))
        self.assertEqual(self.confirmar(primera).status_code, 403)

        self.cliente.force_authenticate(user=self.finanzas)
        for id_guia in (primera, segunda):
            self.confirmar_una_vez(id_guia)
            self.assertEqual(self.contar_movimientos_e_historial(id_guia), (1, 1))
            reintento_guia = self.confirmar(id_guia)
            self.assertEqual(reintento_guia.status_code, 200)
            self.assertFalse(reintento_guia.data["aplicada"])

        guias = self.cliente.get(self.documentos, {"tipo_doc": "GUIA_DESPACHO"})
        self.assertEqual(guias.status_code, 200)
        self.assertTrue(all(guia["tipo_doc"] == "GUIA_DESPACHO" for guia in guias.data))
        ids_listados = {guia["id_documento_compra"] for guia in guias.data}
        self.assertTrue({primera, segunda}.issubset(ids_listados))
        inventario_recibido = self.leer_inventario()
        self.assertEqual(inventario_recibido[0], inventario_anterior[0] + Decimal("5.00"))

        self.cliente.force_authenticate(user=self.bodega)
        sin_permiso = self.crear_documento(
            "FACTURA-DE-GUIAS", tipo_doc="FACTURA", cantidad="5.00", ids_guias=[segunda, primera],
        )
        self.assertEqual(sin_permiso.status_code, 403, sin_permiso.data)

        self.cliente.force_authenticate(user=self.finanzas)
        factura = self.crear_documento(
            "FACTURA-DE-GUIAS", tipo_doc="FACTURA", cantidad="5.00", ids_guias=[segunda, primera],
        )
        self.assertEqual(factura.status_code, 201, factura.data)
        self.assertEqual(factura.data["ids_guias"], [primera, segunda])
        id_factura = factura.data["id_documento_compra"]
        self.confirmar_una_vez(id_factura)
        repetida = self.confirmar(id_factura)
        self.assertEqual(repetida.status_code, 200)
        self.assertFalse(repetida.data["aplicada"])

        facturas = self.cliente.get(self.documentos, {"tipo_doc": "FACTURA"})
        self.assertEqual(facturas.status_code, 200)
        conciliada = next(
            documento for documento in facturas.data
            if documento["id_documento_compra"] == id_factura
        )
        self.assertEqual(conciliada["ids_guias"], [primera, segunda])
        self.assertEqual(conciliada["estado_documento"], "CONFIRMADO")
        self.assertEqual(self.leer_inventario(), inventario_recibido)
        self.assertEqual(self.contar_movimientos_e_historial(id_factura), (0, 0))

        otra_factura = self.crear_documento(
            "FACTURA-GUIA-YA-CONCILIADA", tipo_doc="FACTURA", ids_guias=[primera],
        )
        self.assertEqual(otra_factura.status_code, 409, otra_factura.data)

    def test_cuentas_por_pagar_conserva_el_abono_de_la_guia_conciliada(self):
        id_guia = self.crear_guia("GUIA-ABONADA")
        self.confirmar_una_vez(id_guia)
        pago_guia = reverse("finanzas-pago-proveedor", args=[id_guia])
        datos_pago = {"monto_pagado": "300.00", "medio_pago": "TRANSFERENCIA"}
        self.assertEqual(self.cliente.post(pago_guia, datos_pago, format="json").status_code, 201)
        factura = self.crear_documento("FACTURA-ABONADA", tipo_doc="FACTURA", ids_guias=[id_guia])
        self.assertEqual(factura.status_code, 201, factura.data)
        id_factura = factura.data["id_documento_compra"]
        self.confirmar_una_vez(id_factura)

        listado = self.cliente.get(reverse("finanzas-cuentas-por-pagar"))
        self.assertEqual(listado.status_code, 200, listado.data)
        cuentas = {fila["id_documento_compra"]: fila for fila in listado.data}
        self.assertNotIn(id_guia, cuentas)
        self.assertEqual(cuentas[id_factura]["total_pagado"], "300.00")
        self.assertEqual(self.cliente.post(pago_guia, datos_pago, format="json").status_code, 400)

    def test_rechaza_guias_de_otro_proveedor_o_con_cantidades_y_costos_distintos(self):
        id_guia = self.crear_guia("GUIA-VALIDACION")
        borrador = self.crear_guia("GUIA-SIN-CONFIRMAR")
        self.confirmar_una_vez(id_guia)
        inventario_recibido = self.leer_inventario()
        casos = (
            ("PROVEEDOR", {"id_proveedor": 2, "ids_guias": [id_guia]}),
            ("CANTIDAD", {"cantidad": "1.00", "ids_guias": [id_guia]}),
            ("COSTO", {"costo": "901.00", "ids_guias": [id_guia]}),
            ("BORRADOR", {"ids_guias": [borrador]}),
        )
        for nombre, datos in casos:
            with self.subTest(nombre=nombre):
                factura = self.crear_documento(f"FACTURA-{nombre}", tipo_doc="FACTURA", **datos)
                self.assertEqual(factura.status_code, 400, factura.data)

        boleta = self.crear_documento("BOLETA-CON-GUIA", tipo_doc="BOLETA", ids_guias=[id_guia])
        self.assertEqual(boleta.status_code, 400, boleta.data)
        folios_rechazados = [f"FACTURA-{nombre}" for nombre, _ in casos] + ["BOLETA-CON-GUIA"]
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM documentos_compra WHERE folio_documento = ANY(%s)",
                (folios_rechazados,),
            )
            self.assertEqual(cursor.fetchone()[0], 0)
        self.assertEqual(self.leer_inventario(), inventario_recibido)

    def test_no_concilia_una_guia_si_cardex_revirtio_su_ingreso(self):
        id_guia = self.crear_guia("GUIA-REVERTIDA")
        self.confirmar_una_vez(id_guia)
        factura = self.crear_documento(
            "FACTURA-DE-GUIA-REVERTIDA", tipo_doc="FACTURA", ids_guias=[id_guia],
        )
        self.assertEqual(factura.status_code, 201, factura.data)
        id_factura = factura.data["id_documento_compra"]

        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT id_movimiento FROM movimientos_cardex
                   WHERE id_documento_compra = %s AND tipo_movimiento = 'INGRESO'""",
                (id_guia,),
            )
            id_ingreso = cursor.fetchone()[0]
        self.cliente.force_authenticate(user=self.bodega)
        solicitud = self.cliente.post(
            reverse("inventario-reversas"),
            {"id_movimiento_orig": id_ingreso, "motivo": "Recepción anulada"},
            format="json",
        )
        self.assertEqual(solicitud.status_code, 201, solicitud.data)
        admin = Usuario.objects.get(rol__nombre_rol=ROL_ADMIN_GENERAL)
        self.cliente.force_authenticate(user=admin)
        reversa = self.cliente.post(
            reverse("inventario-resolver-reversa", args=[solicitud.data["id"]]),
            {"aprobar": True},
            format="json",
        )
        self.assertEqual(reversa.status_code, 200, reversa.data)
        self.assertEqual(reversa.data["status"], "APROBADA")
        inventario_revertido = self.leer_inventario()

        self.cliente.force_authenticate(user=self.finanzas)
        resultado = self.confirmar(id_factura)
        self.assertEqual(resultado.status_code, 400, resultado.data)
        self.assertEqual(self.leer_inventario(), inventario_revertido)
        self.assertEqual(self.contar_movimientos_e_historial(id_factura), (0, 0))

    def test_sin_sql_06_facturas_funcionan_y_solo_bloquea_nuevas_recepciones(self):
        guia_recibida = self.crear_guia("GUIA-LEGADO-RECIBIDA")
        self.confirmar_una_vez(guia_recibida)
        guia_pendiente = self.crear_guia("GUIA-LEGADO-PENDIENTE")
        inventario_recibido = self.leer_inventario()
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("DROP TABLE {}.facturas_guias_compra").format(self.esquema))
            cursor.execute(sql.SQL("SET search_path TO {}").format(self.esquema))

        respuesta = self.confirmar(guia_pendiente)
        self.assertEqual(respuesta.status_code, 503, respuesta.data)
        self.assertEqual(self.contar_movimientos_e_historial(guia_pendiente), (0, 0))
        repetida = self.confirmar(guia_recibida)
        self.assertEqual(repetida.status_code, 200, repetida.data)
        self.assertFalse(repetida.data["aplicada"])
        self.assertEqual(self.contar_movimientos_e_historial(guia_recibida), (1, 1))
        self.assertEqual(self.leer_inventario(), inventario_recibido)

        factura = self.crear_documento("FACTURA-LEGADO", tipo_doc="FACTURA")
        self.assertEqual(factura.status_code, 201, factura.data)
        id_factura = factura.data["id_documento_compra"]
        self.confirmar_una_vez(id_factura)
        self.assertEqual(self.contar_movimientos_e_historial(id_factura), (1, 1))
        self.assertEqual(self.leer_inventario()[0], inventario_recibido[0] + Decimal("2.00"))

        documentos = self.cliente.get(self.documentos)
        self.assertEqual(documentos.status_code, 200, documentos.data)
        factura_listada = next(
            documento for documento in documentos.data
            if documento["id_documento_compra"] == id_factura
        )
        self.assertEqual(factura_listada["estado_documento"], "CONFIRMADO")

    def confirmar_desde_conexion(self, barrera, id_documento):
        try:
            with connection.cursor() as cursor:
                self.usar_esquema(cursor)
                cursor.execute("SET statement_timeout = '15s'")
            url = reverse("compras-confirmar-documento", args=[id_documento])
            vista = resolve(url)
            solicitud = APIRequestFactory().post(url)
            force_authenticate(solicitud, user=self.finanzas)
            barrera.wait(timeout=10)
            respuesta = vista.func(solicitud, **vista.kwargs)
            return respuesta.status_code, respuesta.data
        finally:
            connection.close()

    def test_dos_facturas_en_carrera_solo_pueden_conciliar_una_vez_la_guia(self):
        id_guia = self.crear_guia("GUIA-CONCURRENTE")
        self.confirmar_una_vez(id_guia)
        inventario_recibido = self.leer_inventario()

        facturas = []
        for folio in ("FACTURA-CONCURRENTE-A", "FACTURA-CONCURRENTE-B"):
            factura = self.crear_documento(folio, tipo_doc="FACTURA", ids_guias=[id_guia])
            self.assertEqual(factura.status_code, 201, factura.data)
            facturas.append(factura.data["id_documento_compra"])

        barrera = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as grupo:
            tareas = [
                grupo.submit(self.confirmar_desde_conexion, barrera, factura)
                for factura in facturas
            ]
            resultados = [tarea.result(timeout=25) for tarea in tareas]

        self.assertEqual(sorted(estado for estado, _ in resultados), [200, 409], resultados)
        self.assertEqual(self.leer_inventario(), inventario_recibido)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT estado_documento FROM documentos_compra
                WHERE id_documento_compra = ANY(%s)
                ORDER BY estado_documento
                """,
                (facturas,),
            )
            self.assertEqual(cursor.fetchall(), [("BORRADOR",), ("CONFIRMADO",)])
        for id_factura in facturas:
            self.assertEqual(self.contar_movimientos_e_historial(id_factura), (0, 0))
