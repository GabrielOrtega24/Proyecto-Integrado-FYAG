import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from threading import Barrier
from unittest import TestCase, skipUnless
from uuid import uuid4

from django.db import IntegrityError, connection
from django.urls import reverse
from psycopg import connect, sql
from rest_framework.test import APIClient

from app_auth.models import Usuario
from app_cardex.services import resolver_reversa_cardex, solicitar_reversa_cardex

from .confirmacion import confirmar_compra
from .notas_credito import confirmar_nota_credito


TEST_DATABASE_URL = os.environ.get("FYAG_TEST_DATABASE_URL")
SQL_DIR = Path(__file__).resolve().parents[2] / "database"
SQL_NOTAS = (SQL_DIR / "05_notas_credito.sql").read_text(encoding="utf-8")


@skipUnless(TEST_DATABASE_URL, "Configura FYAG_TEST_DATABASE_URL para probar PostgreSQL.")
class NotasCreditoTests(TestCase):
    def setUp(self):
        if connection.vendor != "postgresql" or os.environ.get("DATABASE_URL") != TEST_DATABASE_URL:
            self.skipTest("Usa la base PostgreSQL de pruebas como DATABASE_URL.")

        self.esquema = sql.Identifier(f"prueba_notas_credito_{uuid4().hex}")
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            ruta_anterior = cursor.fetchone()[0]
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(self.esquema))
        self.addCleanup(self.eliminar_esquema, ruta_anterior)

        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("SET search_path TO {}, public").format(self.esquema))
            for nombre in ("01_schema_ddl.sql", "02_seed_data.sql", "04_actualizar_historial_compras.sql"):
                cursor.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))
            self.stock_historico = self.inventario(1)
            cursor.execute(SQL_NOTAS)

        self.cliente = APIClient()
        self.admin, self.finanzas, self.bodega = (Usuario.objects.get(pk=pk) for pk in (1, 2, 3))
        self.cliente.force_authenticate(user=self.finanzas)
        self.notas = reverse("compras-notas-credito")

    def eliminar_esquema(self, ruta_anterior):
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (ruta_anterior,))
            cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(self.esquema))

    @staticmethod
    def inventario(articulo):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT stock_fisico, costo_promedio_pmp, ultimo_costo_compra, precio_lista,
                       (SELECT count(*) FROM historial_precios_compra AS h WHERE h.id_articulo = a.id_articulo)
                FROM articulos AS a WHERE id_articulo = %s
                """,
                (articulo,),
            )
            return cursor.fetchone()

    def datos(self, *, id_factura=3, cantidades=((3, "3.00"),), folio="NC-FYAG-TEST"):
        with connection.cursor() as cursor:
            cursor.execute("SELECT fecha_emision FROM documentos_compra WHERE id_documento_compra = %s", (id_factura,))
            fecha = cursor.fetchone()[0]
        return {
            "id_factura": id_factura, "fecha_emision": fecha.isoformat(),
            "folio_documento": folio, "motivo": "Devolución física de prueba",
            "lineas": [{"id_linea_factura": pk, "cantidad": valor} for pk, valor in cantidades],
        }

    def crear_nota(self, **opciones):
        creada = self.cliente.post(self.notas, self.datos(**opciones), format="json")
        self.assertEqual(creada.status_code, 201, creada.data)
        return creada.data["id_documento_compra"]

    def crear_factura(self, lineas):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, id_usuario_creador, folio_documento, tipo_doc, fecha_emision
                ) VALUES (1, 2, %s, 'FACTURA', CURRENT_DATE)
                RETURNING id_documento_compra
                """,
                (uuid4().hex,),
            )
            factura = cursor.fetchone()[0]
            ids = []
            for articulo, costo in lineas:
                cursor.execute(
                    """
                    INSERT INTO lineas_compra (
                        id_documento_compra, id_articulo, cantidad,
                        precio_unitario_lista, costo_unitario_tasado, subtotal_linea
                    ) VALUES (%s, %s, 2, 1000, %s, 2000)
                    RETURNING id_linea_compra
                    """,
                    (factura, articulo, costo),
                )
                ids.append(cursor.fetchone()[0])
        self.assertTrue(confirmar_compra(connection.connection, factura, self.finanzas.pk))
        return factura, ids

    def test_iva_sobre_neto_descuenta_total_en_cuentas_por_pagar(self):
        cuentas = reverse("finanzas-cuentas-por-pagar")

        def saldo():
            respuesta = self.cliente.get(cuentas)
            self.assertEqual(respuesta.status_code, 200, respuesta.data)
            fila = next(item for item in respuesta.data if item["id_documento_compra"] == 3)
            return Decimal(fila["saldo_pendiente"])

        saldo_inicial = saldo()
        respuesta = self.cliente.post(self.notas, self.datos(), format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        nota = respuesta.data
        self.assertEqual(nota["monto_neto_final"], "1462973.40")
        self.assertEqual(nota["valor_devolucion"], nota["monto_neto_final"])
        self.assertEqual(nota["monto_iva_total"], "277964.95")
        self.assertEqual(nota["monto_total"], "1740938.35")
        self.assertEqual(saldo(), saldo_inicial)

        id_nota = nota["id_documento_compra"]
        # Simula un borrador guardado por la versión anterior.
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE documentos_compra
                SET monto_iva_total = 0, monto_total = monto_neto_final
                WHERE id_documento_compra = %s
                """,
                (id_nota,),
            )
        confirmar = reverse("compras-confirmar-nota-credito", args=[id_nota])
        self.assertEqual(self.cliente.post(confirmar).status_code, 200)
        self.assertEqual(saldo(), saldo_inicial - Decimal(nota["monto_total"]))
        self.assertFalse(self.cliente.post(confirmar).data["aplicada"])

        registradas = self.cliente.get(self.notas).data
        guardada = next(item for item in registradas if item["id_documento_compra"] == id_nota)
        for campo in ("monto_neto_final", "monto_iva_total", "monto_total"):
            self.assertEqual(guardada[campo], nota[campo])

    def test_nota_de_factura_sin_iva_conserva_el_monto_neto(self):
        factura_id, (linea_id,) = self.crear_factura([(1, Decimal("1000.00"))])
        respuesta = self.cliente.post(
            self.notas, self.datos(id_factura=factura_id, cantidades=((linea_id, "1.00"),)),
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["monto_iva_total"], "0.00")
        self.assertEqual(respuesta.data["monto_total"], "1000.00")
        self.assertEqual(respuesta.data["monto_total"], respuesta.data["monto_neto_final"])

    def test_reversa_parcial_a_costo_original_y_migracion_repetible(self):
        with connection.cursor() as cursor:
            cursor.execute(SQL_NOTAS)
        self.assertEqual(self.inventario(1), self.stock_historico)
        linea = reverse("compras-lineas-devolvibles", args=[3])
        devolvibles = self.cliente.get(linea).data
        self.assertEqual(devolvibles[0]["saldo_devolvible"], "8.00")

        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.post(self.notas, self.datos(), format="json").status_code, 403)
        self.cliente.force_authenticate(user=self.finanzas)
        id_nota = self.crear_nota()
        self.assertEqual(self.inventario(1), self.stock_historico)
        self.assertEqual(self.cliente.post(self.notas, self.datos(), format="json").status_code, 409)
        self.assertEqual(self.cliente.post(self.notas, self.datos(cantidades=((3, "9.00"),)), format="json").status_code, 400)

        confirmar = reverse("compras-confirmar-nota-credito", args=[id_nota])
        self.cliente.force_authenticate(user=self.admin)
        aplicada = self.cliente.post(confirmar)
        self.assertEqual(aplicada.status_code, 200, aplicada.data)
        self.assertTrue(aplicada.data["aplicada"])
        self.assertFalse(self.cliente.post(confirmar).data["aplicada"])
        notas = self.cliente.get(self.notas).data
        self.assertEqual(notas[0]["id_confirmador_nc"], self.admin.pk)
        stock_antes, pmp_antes, *anteriores = self.stock_historico
        stock = stock_antes - Decimal("3")
        pmp = ((stock_antes * pmp_antes - Decimal("3") * Decimal("487657.80")) / stock).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )
        self.assertEqual(self.inventario(1), (stock, pmp, *anteriores))
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT i.id_movimiento, m.cantidad, m.id_usuario, l.costo_unitario_tasado
                FROM devoluciones_nota_credito AS d
                JOIN movimientos_cardex AS m ON m.id_movimiento = d.id_movimiento_reversa
                JOIN ingresos_linea_compra AS i ON i.id_linea_compra = d.id_linea_factura
                JOIN lineas_compra AS l ON l.id_linea_compra = d.id_linea_credito
                WHERE m.id_documento_compra = %s
                """,
                (id_nota,),
            )
            self.assertEqual(cursor.fetchall(), [(1, Decimal("-3.00"), self.admin.pk, Decimal("487657.80"))])
            cursor.execute(
                "SELECT id_usuario FROM bitacora_auditoria "
                "WHERE accion = 'REVERSA_NOTA_CREDITO' AND id_registro_afectado = %s",
                (str(id_nota),),
            )
            self.assertEqual(cursor.fetchall(), [(self.admin.pk,)])

    def test_bloquea_confirmacion_directa_y_conserva_historicos(self):
        with self.assertRaises(IntegrityError), connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, id_usuario_creador, id_documento_referencia, tipo_doc,
                    folio_documento, fecha_emision, estado_documento
                ) VALUES (1, 2, 3, 'NOTA_CREDITO', 'NC-INVALIDA', CURRENT_DATE, 'CONFIRMADO')
                """
            )
        with self.assertRaises(IntegrityError), connection.cursor() as cursor:
            cursor.execute(
                "UPDATE documentos_compra SET observaciones = 'otro motivo' "
                "WHERE folio_documento = 'NC-0089'"
            )
        self.assertEqual(self.inventario(1), self.stock_historico)
        sin_factura = {**self.datos(), "id_factura": 99999}
        self.assertEqual(self.cliente.post(self.notas, sin_factura, format="json").status_code, 400)

    def test_sql_rechaza_vincular_una_compensacion_a_otra_factura(self):
        factura, lineas = self.crear_factura(((2, 700),))
        _, otras_lineas = self.crear_factura(((2, 700),))
        id_nota = self.crear_nota(id_factura=factura, cantidades=((lineas[0], "1.00"),))
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO movimientos_cardex (
                    id_articulo, id_usuario, id_documento_compra, tipo_movimiento,
                    cantidad, saldo_stock_resultante, costo_pmp_momento, precio_lista_momento
                ) VALUES (2, %s, %s, 'REVERSA', -1, 1, 700, 1000)
                RETURNING id_movimiento
                """,
                (self.finanzas.pk, id_nota),
            )
            compensacion = cursor.fetchone()[0]
            cursor.execute(
                """
                UPDATE devoluciones_nota_credito
                SET id_linea_factura = %s, id_movimiento_reversa = %s
                WHERE id_linea_credito IN (
                    SELECT id_linea_compra FROM lineas_compra WHERE id_documento_compra = %s
                )
                """,
                (otras_lineas[0], compensacion, id_nota),
            )
            with self.assertRaises(IntegrityError):
                cursor.execute(
                    """
                    UPDATE documentos_compra
                    SET estado_documento = 'CONFIRMADO', reversa_nc_aplicada = TRUE,
                        id_confirmador_nc = %s, fecha_confirmacion_nc = NOW()
                    WHERE id_documento_compra = %s
                    """,
                    (self.finanzas.pk, id_nota),
                )

    def test_rol_inactivo_no_puede_consultar_notas_ni_costos(self):
        with connection.cursor() as cursor:
            cursor.execute("UPDATE roles SET activo = FALSE WHERE id_rol = %s", (self.finanzas.rol_id,))
        self.finanzas.refresh_from_db()
        linea = reverse("compras-lineas-devolvibles", args=[3])
        self.assertEqual(self.cliente.get(linea).status_code, 403)
        self.assertEqual(self.cliente.get(self.notas).status_code, 403)

    def test_limite_acumulado_con_confirmaciones_concurrentes(self):
        primera = self.crear_nota(cantidades=((3, "5.00"),), folio="NC-RN13-1")
        segunda = self.crear_nota(cantidades=((3, "5.00"),), folio="NC-RN13-2")
        barrera = Barrier(2)

        def confirmar(id_nota):
            with connect(TEST_DATABASE_URL, autocommit=True) as conexion:
                conexion.execute(sql.SQL("SET search_path TO {}, public").format(self.esquema))
                barrera.wait(timeout=10)
                try:
                    return confirmar_nota_credito(conexion, id_nota, self.admin.pk)
                except ValueError as error:
                    return str(error)

        with ThreadPoolExecutor(max_workers=2) as executor:
            trabajos = [executor.submit(confirmar, id_nota) for id_nota in (primera, segunda)]
            resultados = [trabajo.result(timeout=15) for trabajo in trabajos]
        self.assertEqual(resultados.count(True), 1)
        self.assertIn("La devolución supera el saldo de la línea original.", resultados)
        self.assertEqual(self.inventario(1)[0], self.stock_historico[0] - Decimal("5"))

        id_nota = self.crear_nota(cantidades=((3, "1.00"),), folio="NC-RN13-UNA")
        with ThreadPoolExecutor(max_workers=2) as executor:
            trabajos = [executor.submit(confirmar, id_nota) for _ in range(2)]
            resultados = [trabajo.result(timeout=15) for trabajo in trabajos]
        self.assertCountEqual(resultados, [True, False])
        self.assertEqual(self.inventario(1)[0], self.stock_historico[0] - Decimal("6"))

    def test_un_error_en_una_linea_revierte_toda_la_nota(self):
        factura, ids = self.crear_factura(((2, 700), (3, 900)))
        with connection.cursor() as cursor:
            cursor.execute("UPDATE articulos SET stock_comprometido = stock_fisico WHERE id_articulo = 3")
        inventario_anterior = (self.inventario(2), self.inventario(3))
        id_nota = self.crear_nota(id_factura=factura, cantidades=((ids[0], "1.00"), (ids[1], "1.00")))
        url = reverse("compras-confirmar-nota-credito", args=[id_nota])
        self.assertEqual(self.cliente.post(url).status_code, 400)
        self.assertEqual((self.inventario(2), self.inventario(3)), inventario_anterior)
        self.assertEqual(self.cliente.get(self.notas).data[0]["estado_documento"], "BORRADOR")
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM movimientos_cardex WHERE id_documento_compra = %s", (id_nota,))
            self.assertEqual(cursor.fetchone(), (0,))

    def test_reversa_operativa_y_nota_no_compensan_dos_veces_el_ingreso(self):
        factura, ids = self.crear_factura(((2, 700), (2, 900)))
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id_linea_compra, id_movimiento FROM ingresos_linea_compra "
                "WHERE id_linea_compra = ANY(%s) ORDER BY id_linea_compra",
                (ids,),
            )
            primero, segundo = cursor.fetchall()
        self.assertNotEqual(primero[1], segundo[1])
        pendiente = solicitar_reversa_cardex(
            usuario=self.bodega, id_movimiento_orig=segundo[1], motivo="Reversa operativa",
        )
        id_nota = self.crear_nota(id_factura=factura, cantidades=((ids[1], "1.00"),))
        url = reverse("compras-confirmar-nota-credito", args=[id_nota])
        self.assertEqual(self.cliente.post(url).status_code, 200)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT i.id_movimiento, l.costo_unitario_tasado
                FROM devoluciones_nota_credito AS d
                JOIN ingresos_linea_compra AS i ON i.id_linea_compra = d.id_linea_factura
                JOIN lineas_compra AS l ON l.id_linea_compra = d.id_linea_credito
                WHERE l.id_documento_compra = %s
                """,
                (id_nota,),
            )
            self.assertEqual(cursor.fetchone(), (segundo[1], Decimal("900.00")))

        resolver = reverse("inventario-resolver-reversa", args=[pendiente.pk])
        self.cliente.force_authenticate(user=self.admin)
        respuesta = self.cliente.post(resolver, {"aprobar": True}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        reversa = solicitar_reversa_cardex(
            usuario=self.bodega, id_movimiento_orig=primero[1], motivo="Otro ingreso",
        )
        creada = self.crear_nota(id_factura=factura, cantidades=((ids[0], "1.00"),), folio="NC-RN13-OTRA")
        resolver_reversa_cardex(admin_usuario=self.admin, id_reversa=reversa.pk, aprobar=True)
        confirmar = reverse("compras-confirmar-nota-credito", args=[creada])
        self.assertEqual(self.cliente.post(confirmar).status_code, 400)
