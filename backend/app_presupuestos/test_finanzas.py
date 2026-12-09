"""
Pruebas del módulo de Finanzas / Cobranzas (dentro de `app_presupuestos`, CU-10):
- CxC: cobros de clientes contra obras FINALIZADAS con presupuesto APROBADO.
- CxP: abonos a documentos de compra pagables y recálculo de estado_pago.
- Idempotencia de abonos, regla única de pagabilidad y validación del filtro.
"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
)
from app_maestros.models import Cliente, Proveedor
from app_obras.models import Obra
from app_obras.serializers import ObraCreacionSerializer

from .finanzas_services import calcular_estado_pago, validar_monto_abono
from .models import Pago, Presupuesto


class FinanzasBaseTests(TestCase):
    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        self.rol_supervisor = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        self.admin = Usuario.objects.create_user(
            rut="30000001-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.finanzas = Usuario.objects.create_user(
            rut="30000002-2", email="finanzas@fyag.cl", nombre_completo="Finanzas", rol=self.rol_finanzas
        )
        self.supervisor = Usuario.objects.create_user(
            rut="30000003-3", email="sup@fyag.cl", nombre_completo="Supervisor", rol=self.rol_supervisor
        )
        self.consulta = Usuario.objects.create_user(
            rut="30000004-4", email="consulta@fyag.cl", nombre_completo="Consulta", rol=self.rol_consulta
        )

        self.cliente = Cliente.objects.create(
            rut="91111222-6",
            razon_social="Cliente Finanzas SpA",
            giro="Servicios",
            direccion="Camino 1",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
            representante_legal_nombre="Ana Pérez",
            representante_legal_rut="11222333-1",
        )
        self.obra = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            codigo_obra="OB-FIN-001",
            nombre_proyecto="Obra de cobranza",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            presupuesto_asignado=Decimal("100000.00"),
        )
        self.client = APIClient()


class CuentasPorCobrarTests(FinanzasBaseTests):
    def setUp(self):
        super().setUp()
        # La obra de cobranza debe estar FINALIZADA y con un presupuesto APROBADO
        # del mismo cliente para poder facturarse (regla CxC).
        self.presupuesto = Presupuesto.objects.create(
            cliente=self.cliente,
            usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-FIN-BASE",
            monto_estimado_neto=Decimal("100000.00"),
            margen_esperado_pct=Decimal("0.00"),
            estado="APROBADO",
        )
        self.obra.estado_actual = "FINALIZADA"
        self.obra.id_presupuesto = self.presupuesto.id_presupuesto
        self.obra.save(update_fields=["estado_actual", "id_presupuesto"])

    def _cobrar(self, usuario, id_obra, **body):
        self.client.force_authenticate(user=usuario)
        payload = {"monto_pagado": "40000.00", "medio_pago": "TRANSFERENCIA"}
        payload.update(body)
        return self.client.post(
            reverse("finanzas-cobro-cliente", args=[id_obra]), payload, format="json"
        )

    def test_registrar_cobro_crea_pago_y_reduce_saldo(self):
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["tipo_flujo"], "COBRO_CLIENTE")
        self.assertTrue(
            Pago.objects.filter(obra=self.obra, tipo_flujo="COBRO_CLIENTE").exists()
        )

        self.client.force_authenticate(user=self.finanzas)
        lista = self.client.get(reverse("finanzas-cuentas-por-cobrar")).json()
        fila = next(item for item in lista if item["id_obra"] == self.obra.id_obra)
        self.assertEqual(fila["monto_a_cobrar"], "100000.00")
        self.assertEqual(fila["total_cobrado"], "40000.00")
        self.assertEqual(fila["saldo_pendiente"], "60000.00")

    def test_cobro_excede_saldo_rechazado(self):
        resp = self._cobrar(self.finanzas, self.obra.id_obra, monto_pagado="200000.00")
        self.assertEqual(resp.status_code, 400)

    def test_cobro_obra_cancelada_rechazado(self):
        self.obra.estado_actual = "CANCELADA"
        self.obra.save(update_fields=["estado_actual"])
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 400)

    def test_cobro_obra_no_finalizada_rechazado(self):
        self.obra.estado_actual = "EN_PROCESO"
        self.obra.save(update_fields=["estado_actual"])
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 400)

    def test_cobro_sin_presupuesto_aprobado_rechazado(self):
        self.obra.id_presupuesto = None
        self.obra.save(update_fields=["id_presupuesto"])
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 400)

    def test_cobro_presupuesto_otro_cliente_rechazado(self):
        otro_cliente = Cliente.objects.create(
            rut="92222333-7",
            razon_social="Otro Cliente SpA",
            giro="Servicios",
            direccion="Camino 2",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
            representante_legal_nombre="Luis Soto",
            representante_legal_rut="12333444-2",
        )
        presupuesto_ajeno = Presupuesto.objects.create(
            cliente=otro_cliente,
            usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-AJENO",
            monto_estimado_neto=Decimal("100000.00"),
            margen_esperado_pct=Decimal("0.00"),
            estado="APROBADO",
        )
        self.obra.id_presupuesto = presupuesto_ajeno.id_presupuesto
        self.obra.save(update_fields=["id_presupuesto"])
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 400)

    def test_cobro_obra_sin_monto_rechazado(self):
        self.obra.presupuesto_asignado = Decimal("0.00")
        self.obra.save(update_fields=["presupuesto_asignado"])
        self.presupuesto.monto_estimado_neto = Decimal("0.00")
        self.presupuesto.save(update_fields=["monto_estimado_neto"])
        resp = self._cobrar(self.finanzas, self.obra.id_obra)
        self.assertEqual(resp.status_code, 400)

    def test_consulta_no_puede_registrar_abono(self):
        resp = self._cobrar(self.consulta, self.obra.id_obra)
        self.assertEqual(resp.status_code, 403)

    def test_cxc_usa_presupuesto_aprobado_si_no_hay_asignado(self):
        self.obra.presupuesto_asignado = Decimal("0.00")
        self.obra.save(update_fields=["presupuesto_asignado"])

        self.client.force_authenticate(user=self.finanzas)
        lista = self.client.get(reverse("finanzas-cuentas-por-cobrar")).json()
        fila = next(item for item in lista if item["id_obra"] == self.obra.id_obra)
        self.assertEqual(fila["monto_a_cobrar"], "100000.00")

    def test_cxc_lista_excluye_obras_no_finalizadas(self):
        obra_en_proceso = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            codigo_obra="OB-FIN-002",
            nombre_proyecto="Obra en proceso",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            id_presupuesto=self.presupuesto.id_presupuesto,
            presupuesto_asignado=Decimal("100000.00"),
        )
        self.client.force_authenticate(user=self.finanzas)
        lista = self.client.get(reverse("finanzas-cuentas-por-cobrar")).json()
        ids = {item["id_obra"] for item in lista}
        self.assertIn(self.obra.id_obra, ids)
        self.assertNotIn(obra_en_proceso.id_obra, ids)

    def test_cobro_idempotente_no_duplica(self):
        primera = self._cobrar(self.finanzas, self.obra.id_obra, idempotency_key="cobro-k1")
        segunda = self._cobrar(self.finanzas, self.obra.id_obra, idempotency_key="cobro-k1")
        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 201)
        self.assertEqual(
            Pago.objects.filter(obra=self.obra, tipo_flujo="COBRO_CLIENTE").count(), 1
        )

    def test_cobro_idempotencia_datos_distintos_rechazado(self):
        self._cobrar(self.finanzas, self.obra.id_obra, idempotency_key="cobro-k2")
        resp = self._cobrar(
            self.finanzas, self.obra.id_obra, monto_pagado="30000.00", idempotency_key="cobro-k2"
        )
        self.assertEqual(resp.status_code, 400)


class CuentasPorPagarTests(FinanzasBaseTests):
    def _pagar(self, usuario, id_documento, **body):
        self.client.force_authenticate(user=usuario)
        payload = {"monto_pagado": "400.00", "medio_pago": "TRANSFERENCIA"}
        payload.update(body)
        return self.client.post(
            reverse("finanzas-pago-proveedor", args=[id_documento]), payload, format="json"
        )

    def _documento(self, **overrides):
        data = {
            "id_documento_compra": 1,
            "monto_total": Decimal("1000.00"),
            "estado_pago": "PENDIENTE",
            "estado_documento": "CONFIRMADO",
            "total_pagado": Decimal("0.00"),
            "total_notas_credito": Decimal("0.00"),
        }
        data.update(overrides)
        return data

    @patch("app_presupuestos.finanzas_services._actualizar_estado_pago_documento")
    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_registrar_pago_parcial(self, mock_pagable, mock_doc, mock_update):
        mock_pagable.return_value = [self._documento()]
        mock_doc.return_value = self._documento()
        resp = self._pagar(self.finanzas, 1)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["tipo_flujo"], "PAGO_PROVEEDOR")
        self.assertTrue(Pago.objects.filter(id_documento_compra=1).exists())
        mock_update.assert_called_once_with(1, "PARCIAL")

    @patch("app_presupuestos.finanzas_services._actualizar_estado_pago_documento")
    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_pago_completo_marca_pagado(self, mock_pagable, mock_doc, mock_update):
        mock_pagable.return_value = [self._documento()]
        mock_doc.return_value = self._documento()
        resp = self._pagar(self.finanzas, 1, monto_pagado="1000.00")
        self.assertEqual(resp.status_code, 201)
        mock_update.assert_called_once_with(1, "PAGADO")

    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_pago_excede_saldo_rechazado(self, mock_pagable, mock_doc):
        mock_pagable.return_value = [self._documento()]
        mock_doc.return_value = self._documento()
        resp = self._pagar(self.finanzas, 1, monto_pagado="1200.00")
        self.assertEqual(resp.status_code, 400)

    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_pago_documento_no_confirmado_rechazado(self, mock_pagable, mock_doc):
        mock_pagable.return_value = []
        mock_doc.return_value = self._documento(estado_documento="BORRADOR")
        resp = self._pagar(self.finanzas, 1)
        self.assertEqual(resp.status_code, 400)

    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    def test_pago_documento_inexistente_404(self, mock_doc):
        mock_doc.return_value = None
        resp = self._pagar(self.finanzas, 999)
        self.assertEqual(resp.status_code, 404)

    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    def test_supervisor_no_puede_registrar_pago(self, mock_doc):
        mock_doc.return_value = self._documento()
        resp = self._pagar(self.supervisor, 1)
        self.assertEqual(resp.status_code, 403)

    @patch("app_presupuestos.finanzas_services._actualizar_estado_pago_documento")
    @patch("app_presupuestos.finanzas_services._obtener_documento_compra")
    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_pago_idempotente_no_duplica(self, mock_pagable, mock_doc, mock_update):
        mock_pagable.return_value = [self._documento()]
        mock_doc.return_value = self._documento()
        primera = self._pagar(self.finanzas, 1, idempotency_key="pago-k1")
        segunda = self._pagar(self.finanzas, 1, idempotency_key="pago-k1")
        self.assertEqual(primera.status_code, 201)
        self.assertEqual(segunda.status_code, 201)
        self.assertEqual(Pago.objects.filter(id_documento_compra=1).count(), 1)

    @patch("app_presupuestos.finanzas_services._consultar_documentos_por_pagar")
    def test_listar_cxp_calcula_saldo(self, mock_rows):
        mock_rows.return_value = [
            {
                "id_documento_compra": 1,
                "tipo_doc": "FACTURA",
                "folio_documento": "F-1",
                "proveedor": "Proveedor SpA",
                "fecha_emision": None,
                "fecha_vencimiento": None,
                "monto_total": Decimal("1000.00"),
                "estado_pago": "PARCIAL",
                "total_pagado": Decimal("400.00"),
                "total_notas_credito": Decimal("0.00"),
            }
        ]
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("finanzas-cuentas-por-pagar"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()[0]["saldo_pendiente"], "600.00")


class CxpIntegracionSqliteTests(FinanzasBaseTests):
    """Ejecuta el SQL real de CxP sobre SQLite creando `documentos_compra` solo en el test.

    `documentos_compra` no tiene modelo ORM (Compras usa SQL crudo y Postgres real),
    así que aquí se crea una tabla mínima con las columnas que consume Finanzas.
    """

    def setUp(self):
        super().setUp()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS documentos_compra (
                    id_documento_compra INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_proveedor INTEGER NOT NULL,
                    id_documento_referencia INTEGER,
                    tipo_doc VARCHAR(20) NOT NULL,
                    folio_documento VARCHAR(40) NOT NULL,
                    fecha_emision DATE NOT NULL,
                    fecha_vencimiento DATE,
                    monto_total NUMERIC(14,2) NOT NULL,
                    estado_pago VARCHAR(20) NOT NULL,
                    estado_documento VARCHAR(20) NOT NULL
                )
                """
            )
            cursor.execute("DELETE FROM documentos_compra")
        self.proveedor = Proveedor.objects.create(
            rut="96111222-3",
            razon_social="Proveedor Integración SpA",
            giro="Insumos",
            direccion="Calle 2",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
        )
        self.id_documento = self._insertar_documento("FACTURA", "F-INT-1", Decimal("1000.00"))

    def _insertar_documento(self, tipo_doc, folio, monto, referencia=None):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, id_documento_referencia, tipo_doc, folio_documento,
                    fecha_emision, monto_total, estado_pago, estado_documento
                ) VALUES (%s, %s, %s, %s, %s, %s, 'PENDIENTE', 'CONFIRMADO')
                """,
                (self.proveedor.id_proveedor, referencia, tipo_doc, folio,
                 self.obra.fecha_creacion, monto),
            )
            return cursor.lastrowid

    def _pagar(self, monto, id_documento=None):
        self.client.force_authenticate(user=self.finanzas)
        return self.client.post(
            reverse("finanzas-pago-proveedor", args=[id_documento or self.id_documento]),
            {"monto_pagado": monto, "medio_pago": "TRANSFERENCIA"},
            format="json",
        )

    def _estado_pago_actual(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT estado_pago FROM documentos_compra WHERE id_documento_compra = %s",
                (self.id_documento,),
            )
            return cursor.fetchone()[0]

    def test_abono_real_actualiza_estado_parcial(self):
        resp = self._pagar("400.00")
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(Pago.objects.filter(id_documento_compra=self.id_documento).exists())
        self.assertEqual(self._estado_pago_actual(), "PARCIAL")

    def test_abono_completo_marca_pagado(self):
        self._pagar("1000.00")
        self.assertEqual(self._estado_pago_actual(), "PAGADO")

    def test_sobrepago_real_rechazado(self):
        resp = self._pagar("1200.00")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self._estado_pago_actual(), "PENDIENTE")

    def test_listar_cxp_real(self):
        self._pagar("400.00")
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("finanzas-cuentas-por-pagar"))
        self.assertEqual(resp.status_code, 200)
        fila = next(item for item in resp.json() if item["id_documento_compra"] == self.id_documento)
        self.assertEqual(fila["monto_total"], "1000.00")
        self.assertEqual(fila["total_pagado"], "400.00")
        self.assertEqual(fila["saldo_pendiente"], "600.00")
        self.assertEqual(fila["estado_pago"], "PARCIAL")

    def test_guia_facturada_no_se_duplica_en_cxp(self):
        guia_id = self._insertar_documento("GUIA_DESPACHO", "G-1", Decimal("500.00"))
        factura_id = self._insertar_documento(
            "FACTURA", "F-2", Decimal("500.00"), referencia=guia_id
        )
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("finanzas-cuentas-por-pagar"))
        ids = {item["id_documento_compra"] for item in resp.json()}
        self.assertIn(factura_id, ids)
        self.assertNotIn(guia_id, ids)

    def test_pagar_guia_consolidada_rechazado(self):
        guia_id = self._insertar_documento("GUIA_DESPACHO", "G-2", Decimal("500.00"))
        self._insertar_documento("FACTURA", "F-3", Decimal("500.00"), referencia=guia_id)
        resp = self._pagar("100.00", id_documento=guia_id)
        self.assertEqual(resp.status_code, 400)

    def test_pago_previo_de_guia_reduce_el_saldo_de_la_factura(self):
        guia_id = self._insertar_documento("GUIA_DESPACHO", "G-PRE", Decimal("500.00"))
        self.assertEqual(self._pagar("300.00", id_documento=guia_id).status_code, 201)
        factura_id = self._insertar_documento(
            "FACTURA", "F-PRE", Decimal("500.00"), referencia=guia_id,
        )
        self.assertEqual(self._pagar("201.00", id_documento=factura_id).status_code, 400)
        self.assertEqual(self._pagar("200.00", id_documento=factura_id).status_code, 201)

    def test_nota_confirmada_reduce_saldo_y_limita_el_pago(self):
        self._insertar_documento(
            "NOTA_CREDITO", "NC-1", Decimal("400.00"), referencia=self.id_documento,
        )
        self.client.force_authenticate(user=self.finanzas)
        respuesta = self.client.get(reverse("finanzas-cuentas-por-pagar"))
        self.assertEqual(respuesta.status_code, 200)
        fila = next(x for x in respuesta.json() if x["id_documento_compra"] == self.id_documento)
        self.assertEqual(fila["total_notas_credito"], "400.00")
        self.assertEqual(fila["saldo_pendiente"], "600.00")
        self.assertEqual(self._pagar("600.01").status_code, 400)
        self.assertEqual(self._pagar("600.00").status_code, 201)
        self.assertEqual(self._estado_pago_actual(), "PAGADO")

    def test_pagar_guia_no_facturada_permitido(self):
        guia_id = self._insertar_documento("GUIA_DESPACHO", "G-3", Decimal("500.00"))
        resp = self._pagar("100.00", id_documento=guia_id)
        self.assertEqual(resp.status_code, 201)


class ReglasPurasTests(TestCase):
    def test_calcular_estado_pago(self):
        self.assertEqual(calcular_estado_pago(Decimal("1000.00"), Decimal("0.00")), "PENDIENTE")
        self.assertEqual(calcular_estado_pago(Decimal("1000.00"), Decimal("400.00")), "PARCIAL")
        self.assertEqual(calcular_estado_pago(Decimal("1000.00"), Decimal("1000.00")), "PAGADO")

    def test_validar_monto_abono(self):
        from rest_framework.exceptions import ValidationError

        validar_monto_abono(Decimal("400.00"), Decimal("1000.00"))
        with self.assertRaises(ValidationError):
            validar_monto_abono(Decimal("0.00"), Decimal("1000.00"))
        with self.assertRaises(ValidationError):
            validar_monto_abono(Decimal("1200.00"), Decimal("1000.00"))


class RolInactivoTests(FinanzasBaseTests):
    def test_rol_inactivo_no_autoriza_finanzas(self):
        self.rol_finanzas.activo = False
        self.rol_finanzas.save(update_fields=["activo"])
        self.finanzas.refresh_from_db()
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("finanzas-cuentas-por-cobrar"))
        self.assertEqual(resp.status_code, 403)


class FiltroClientePresupuestosTests(FinanzasBaseTests):
    def test_filtro_cliente_invalido_devuelve_400(self):
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("presupuestos-lista"), {"client": "abc"})
        self.assertEqual(resp.status_code, 400)

    def test_filtro_cliente_valido_devuelve_200(self):
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(
            reverse("presupuestos-lista"), {"client": str(self.cliente.id_cliente)}
        )
        self.assertEqual(resp.status_code, 200)


class ObraPresupuestoCreacionTests(FinanzasBaseTests):
    """El alta de obra valida y guarda `id_presupuesto` (APROBADO y del mismo cliente)."""

    def _payload(self, presupuesto_id):
        return {
            "code": "OB-NEW-1",
            "name": "Nueva obra",
            "clientId": self.cliente.id_cliente,
            "location": "Chillán",
            "serviceType": "PROYECTO",
            "supervisorId": self.supervisor.id_usuario,
            "presupuestoId": presupuesto_id,
        }

    def _serializer(self, presupuesto_id):
        request = SimpleNamespace(user=self.admin)
        return ObraCreacionSerializer(
            data=self._payload(presupuesto_id), context={"request": request}
        )

    def test_presupuesto_aprobado_mismo_cliente_valido(self):
        presupuesto = Presupuesto.objects.create(
            cliente=self.cliente,
            usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-OK",
            monto_estimado_neto=Decimal("1000.00"),
            margen_esperado_pct=Decimal("0.00"),
            estado="APROBADO",
        )
        serializer = self._serializer(presupuesto.id_presupuesto)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["id_presupuesto"], presupuesto.id_presupuesto)

    def test_presupuesto_no_aprobado_rechazado(self):
        presupuesto = Presupuesto.objects.create(
            cliente=self.cliente,
            usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-BORR",
            monto_estimado_neto=Decimal("1000.00"),
            margen_esperado_pct=Decimal("0.00"),
            estado="BORRADOR",
        )
        serializer = self._serializer(presupuesto.id_presupuesto)
        self.assertFalse(serializer.is_valid())
        self.assertIn("presupuestoId", serializer.errors)

    def test_presupuesto_otro_cliente_rechazado(self):
        otro_cliente = Cliente.objects.create(
            rut="93333444-8",
            razon_social="Cliente Ajeno SpA",
            giro="Servicios",
            direccion="Camino 3",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
            representante_legal_nombre="Eva Díaz",
            representante_legal_rut="13444555-3",
        )
        presupuesto = Presupuesto.objects.create(
            cliente=otro_cliente,
            usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-AJENO-2",
            monto_estimado_neto=Decimal("1000.00"),
            margen_esperado_pct=Decimal("0.00"),
            estado="APROBADO",
        )
        serializer = self._serializer(presupuesto.id_presupuesto)
        self.assertFalse(serializer.is_valid())
        self.assertIn("presupuestoId", serializer.errors)

    def test_presupuesto_inexistente_rechazado(self):
        serializer = self._serializer(999999)
        self.assertFalse(serializer.is_valid())
        self.assertIn("presupuestoId", serializer.errors)
