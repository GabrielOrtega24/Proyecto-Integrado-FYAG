"""Contrato de CU-14: semáforos y motor de alertas del dashboard gerencial.

Cubre semáforo de presupuesto (verde/amarillo/rojo/sin presupuesto), semáforo de
stock (crítico/bajo/ok), facturas de proveedores vencidas y por vencer, cuentas
por cobrar pendientes con antigüedad, permisos y envío por correo.
"""

from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.core import mail
from django.core.management import call_command, CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_TECNICO
from app_maestros.models import Articulo, Categoria, Cliente, Proveedor
from app_obras.models import Obra
from app_presupuestos.models import Pago, Presupuesto


class RaisingEmailBackend:
    """Backend que simula un SMTP caído para probar el contrato 503."""

    def __init__(self, *args, **kwargs):
        pass

    def open(self):
        return self

    def close(self):
        pass

    def send_messages(self, messages):
        raise RuntimeError("SMTP simulated failure")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AlertasDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        cls.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        cls.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=3)

        cls.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin", rol=cls.rol_admin
        )
        cls.finanzas = Usuario.objects.create_user(
            rut="12345678-5", email="finanzas@fyag.cl", nombre_completo="Finanzas", rol=cls.rol_finanzas
        )
        cls.tecnico = Usuario.objects.create_user(
            rut="16666666-6", email="tec@fyag.cl", nombre_completo="Técnico", rol=cls.rol_tecnico
        )

        cls.cliente = Cliente.objects.create(
            rut="81111222-6", razon_social="Cliente Alertas SpA", giro="Agro",
            direccion="Camino 1", region="Ñuble", comuna="Chillán", ciudad="Chillán",
            representante_legal_nombre="Ana Pérez", representante_legal_rut="12345678-5",
        )
        cls.proveedor = Proveedor.objects.create(
            rut="96111222-3", razon_social="Proveedor Alertas SpA", giro="Insumos",
            direccion="Calle 2", region="Ñuble", comuna="Chillán", ciudad="Chillán",
        )

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.finanzas)
        self.url = "/api/v1/dashboard/alerts/"
        self.url_envio = "/api/v1/dashboard/alerts/send/"
        mail.outbox = []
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

    def _obra(self, codigo, presupuesto, costo, estado="EN_PROCESO", **extra):
        return Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.admin,
            codigo_obra=codigo,
            nombre_proyecto=f"Proyecto {codigo}",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            estado_actual=estado,
            presupuesto_asignado=Decimal(presupuesto),
            costo_acumulado_real=Decimal(costo),
            **extra,
        )

    def _documento(self, folio, vencimiento, monto, estado_pago="PENDIENTE", tipo="FACTURA"):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, tipo_doc, folio_documento, fecha_emision,
                    fecha_vencimiento, monto_total, estado_pago, estado_documento
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'CONFIRMADO')
                """,
                (
                    self.proveedor.pk,
                    tipo,
                    folio,
                    (timezone.localdate() - timedelta(days=10)).isoformat(),
                    vencimiento.isoformat() if vencimiento else None,
                    str(monto),
                    estado_pago,
                ),
            )

    def test_semaforo_presupuesto_por_colores(self):
        self._obra("OB-VERDE", "1000.00", "500.00")
        self._obra("OB-AMARILLO", "1000.00", "900.00")
        self._obra("OB-ROJO", "1000.00", "1200.00")
        self._obra("OB-SIN", "0.00", "50.00")

        respuesta = self.api.get(self.url)
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        semaforo = respuesta.data["budgetTrafficLight"]
        self.assertEqual(semaforo["green"], 1)
        self.assertEqual(semaforo["yellow"], 1)
        self.assertEqual(semaforo["red"], 1)
        self.assertEqual(semaforo["noBudget"], 1)
        estados = {obra["code"]: obra["status"] for obra in semaforo["works"]}
        self.assertEqual(estados["OB-VERDE"], "GREEN")
        self.assertEqual(estados["OB-AMARILLO"], "YELLOW")
        self.assertEqual(estados["OB-ROJO"], "RED")
        self.assertEqual(estados["OB-SIN"], "NO_BUDGET")

    def test_semaforo_stock_critico_bajo_y_ok(self):
        categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        for sku, stock in (("REP-OK", "10.00"), ("REP-BAJO", "6.00"), ("REP-CRIT", "3.00")):
            Articulo.objects.create(
                categoria=categoria, codigo_sku=sku, nombre=sku,
                ubicacion_bodega="A-1", stock_fisico=Decimal(stock),
                stock_minimo_critico=Decimal("5.00"),
            )
        semaforo = self.api.get(self.url).data["stockTrafficLight"]
        self.assertEqual(semaforo["ok"], 1)
        self.assertEqual(semaforo["low"], 1)
        self.assertEqual(semaforo["critical"], 1)
        estados = {item["sku"]: item["status"] for item in semaforo["items"]}
        self.assertEqual(estados["REP-CRIT"], "CRITICAL")
        self.assertEqual(estados["REP-BAJO"], "LOW")
        self.assertNotIn("REP-OK", estados)

    def test_semaforo_stock_clasifica_por_disponible_y_no_por_fisico(self):
        """RN-17: el stock crítico se mide sobre el disponible.

        Diez unidades físicas con siete comprometidas dejan tres disponibles:
        el semáforo debe marcarlo crítico aunque el físico supere el mínimo.
        """
        categoria = Categoria.objects.create(nombre="Reservados", codigo_prefijo="RSV")
        Articulo.objects.create(
            categoria=categoria, codigo_sku="RSV-TOTAL", nombre="Reservado total",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
            stock_comprometido=Decimal("7.00"), stock_minimo_critico=Decimal("5.00"),
        )
        Articulo.objects.create(
            categoria=categoria, codigo_sku="RSV-PARCIAL", nombre="Reservado parcial",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
            stock_comprometido=Decimal("4.00"), stock_minimo_critico=Decimal("5.00"),
        )

        semaforo = self.api.get(self.url).data["stockTrafficLight"]

        estados = {item["sku"]: item["status"] for item in semaforo["items"]}
        self.assertEqual(estados["RSV-TOTAL"], "CRITICAL")
        self.assertEqual(estados["RSV-PARCIAL"], "LOW")
        self.assertEqual(semaforo["critical"], 1)
        self.assertEqual(semaforo["low"], 1)

    def test_resumen_cuenta_solo_criticos_y_el_semaforo_separa_los_bajos(self):
        """El KPI "Stock crítico" cuenta solo CRITICAL; el LOW queda en el semáforo."""
        categoria = Categoria.objects.create(nombre="Alertas", codigo_prefijo="ALR")
        Articulo.objects.create(
            categoria=categoria, codigo_sku="ALR-CRIT", nombre="Crítico",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
            stock_comprometido=Decimal("7.00"), stock_minimo_critico=Decimal("5.00"),
        )
        Articulo.objects.create(
            categoria=categoria, codigo_sku="ALR-BAJO", nombre="Bajo",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
            stock_comprometido=Decimal("4.00"), stock_minimo_critico=Decimal("5.00"),
        )
        Articulo.objects.create(
            categoria=categoria, codigo_sku="ALR-OK", nombre="Suficiente",
            ubicacion_bodega="A-1", stock_fisico=Decimal("100.00"),
            stock_comprometido=Decimal("0.00"), stock_minimo_critico=Decimal("5.00"),
        )

        resumen = self.api.get("/api/v1/dashboard/summary/")

        self.assertEqual(resumen.status_code, 200, resumen.data)
        self.assertEqual(resumen.data["lowStockCount"], 1)

    def test_facturas_vencidas_por_vencer_y_sin_fecha(self):
        hoy = timezone.localdate()
        self._documento("F-VENCIDA", hoy - timedelta(days=3), "1000.00")
        self._documento("F-PRÓXIMA", hoy + timedelta(days=2), "500.00")
        self._documento("F-LEJANA", hoy + timedelta(days=30), "300.00")
        self._documento("F-PAGADA", hoy - timedelta(days=1), "100.00", estado_pago="PAGADO")
        self._documento("F-SIN-FECHA", None, "200.00")

        datos = self.api.get(self.url).data["payablesDue"]
        vencidas = {item["folio"]: item for item in datos["overdue"]}
        proximas = {item["folio"]: item for item in datos["dueSoon"]}
        self.assertIn("F-VENCIDA", vencidas)
        self.assertEqual(vencidas["F-VENCIDA"]["daysLeft"], -3)
        self.assertAlmostEqual(float(vencidas["F-VENCIDA"]["outstanding"]), 1000.0)
        self.assertIn("F-PRÓXIMA", proximas)
        self.assertNotIn("F-LEJANA", vencidas)
        self.assertNotIn("F-LEJANA", proximas)
        self.assertNotIn("F-PAGADA", vencidas)
        self.assertEqual(datos["withoutDueDate"], 1)

    def test_cuentas_por_cobrar_pendientes_con_antiguedad(self):
        presupuesto = Presupuesto.objects.create(
            cliente=self.cliente, usuario_emisor=self.finanzas,
            codigo_presupuesto="PRES-ALERTA", monto_estimado_neto=Decimal("1000.00"),
            estado="APROBADO",
        )
        obra = self._obra(
            "OB-COBRO", "1000.00", "200.00", estado="FINALIZADA",
            id_presupuesto=presupuesto.pk,
            fecha_creacion=timezone.localdate() - timedelta(days=40),
        )
        pagada = self._obra(
            "OB-PAGADA", "500.00", "100.00", estado="FINALIZADA",
            id_presupuesto=presupuesto.pk,
            fecha_creacion=timezone.localdate() - timedelta(days=10),
        )
        Pago.objects.create(
            obra=pagada, usuario_registro=self.finanzas, tipo_flujo="COBRO_CLIENTE",
            monto_pagado=Decimal("500.00"), medio_pago="TRANSFERENCIA",
        )

        datos = self.api.get(self.url).data["receivables"]
        pendientes = {item["workCode"]: item for item in datos["items"]}
        self.assertEqual(set(pendientes), {"OB-COBRO"})
        self.assertEqual(pendientes["OB-COBRO"]["ageDays"], 40)
        self.assertAlmostEqual(float(pendientes["OB-COBRO"]["outstanding"]), 1000.0)
        self.assertAlmostEqual(float(datos["totalOutstanding"]), 1000.0)
        self.assertEqual(obra.estado_actual, "FINALIZADA")

    def test_permisos_y_parametro_dias_invalido(self):
        self.api.force_authenticate(user=self.admin)
        self.assertEqual(self.api.get(self.url).status_code, 200)
        self.api.force_authenticate(user=self.tecnico)
        self.assertEqual(self.api.get(self.url).status_code, 403)
        self.api.force_authenticate(user=None)
        self.assertEqual(self.api.get(self.url).status_code, 401)

        self.api.force_authenticate(user=self.finanzas)
        self.assertEqual(self.api.get(self.url, {"dias": "abc"}).status_code, 400)
        self.assertEqual(self.api.get(self.url, {"dias": "-1"}).status_code, 400)

    def test_envio_de_alertas_a_finanzas_con_auditoria(self):
        self._obra("OB-ROJO", "100.00", "200.00")
        respuesta = self.api.post(self.url_envio, {"dias": 7}, format="json")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["finanzas@fyag.cl"])
        self.assertIn("Alertas", mail.outbox[0].subject)
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="ENVIAR_ALERTAS").count(), 1
        )

    def test_comando_programado_entrega_y_audita_sin_usuario(self):
        salida = StringIO()
        call_command("enviar_alertas_dashboard", dias=7, stdout=salida)

        self.assertIn("1 destinatarios", salida.getvalue())
        self.assertEqual(mail.outbox[0].to, ["finanzas@fyag.cl"])
        evento = BitacoraAuditoria.objects.get(accion="ENVIAR_ALERTAS")
        self.assertIsNone(evento.usuario_id)
        self.assertEqual(evento.motivo, "Despacho programado de alertas")
        with self.assertRaises(CommandError):
            call_command("enviar_alertas_dashboard", dias=-1, stdout=salida)
        self.assertEqual(len(mail.outbox), 1)

    def test_envio_sin_destinatarios_devuelve_400(self):
        self.finanzas.activo = False
        self.finanzas.save(update_fields=["activo"])
        self.api.force_authenticate(user=self.admin)
        respuesta = self.api.post(self.url_envio, {}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

    def test_dias_post_body_float_es_400(self):
        respuesta = self.api.post(self.url_envio, {"dias": 5.5}, format="json")
        self.assertEqual(respuesta.status_code, 400)

    def test_dias_post_body_booleano_es_400(self):
        respuesta = self.api.post(self.url_envio, {"dias": True}, format="json")
        self.assertEqual(respuesta.status_code, 400)

    def test_presupuesto_sobrecosto_por_centavos_es_rojo(self):
        self._obra("OB-1001", "1000.00", "1000.01")
        estados = {
            obra["code"]: obra["status"]
            for obra in self.api.get(self.url).data["budgetTrafficLight"]["works"]
        }
        self.assertEqual(estados["OB-1001"], "RED")

    def test_presupuesto_justo_bajo_80_es_verde(self):
        self._obra("OB-79996", "1000.00", "799.96")
        estados = {
            obra["code"]: obra["status"]
            for obra in self.api.get(self.url).data["budgetTrafficLight"]["works"]
        }
        self.assertEqual(estados["OB-79996"], "GREEN")

    def test_post_send_tecnico_403(self):
        self.api.force_authenticate(user=self.tecnico)
        self.assertEqual(
            self.api.post(self.url_envio, {}, format="json").status_code, 403
        )

    @override_settings(EMAIL_BACKEND="app_reportes.test_alertas.RaisingEmailBackend")
    def test_smtp_falla_503_sin_auditoria(self):
        self._obra("OB-ROJO", "100.00", "200.00")
        respuesta = self.api.post(self.url_envio, {"dias": 7}, format="json")
        self.assertEqual(respuesta.status_code, 503)
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="ENVIAR_ALERTAS").count(), 0
        )
