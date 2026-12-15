"""
Pruebas unitarias e integrales del módulo de Obras (`app_obras`):
- Creación de obras y trazabilidad inicial (CU-09).
- Máquina de estados RN-07, RN-08, RN-09 y RN-10.
- Segregación RBAC (Supervisor, Bodega, Finanzas, Admin General, Consulta).
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_cardex.models import EgresoObra, MovimientoCardex
from app_cardex.services import ejecutar_despacho_seguro_a_obra
from app_maestros.models import Articulo, Categoria, Cliente

from .models import HistorialEstadoObra, Obra
from .services import _obras_con_bloqueo_pesimista


class MaquinaEstadosObraTests(TestCase):
    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        self.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=3)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        self.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.finanzas = Usuario.objects.create_user(
            rut="12222222-2", email="finanzas@fyag.cl", nombre_completo="Finanzas", rol=self.rol_finanzas
        )
        self.bodega = Usuario.objects.create_user(
            rut="13333333-3", email="bodega@fyag.cl", nombre_completo="Bodega", rol=self.rol_bodega
        )
        self.supervisor = Usuario.objects.create_user(
            rut="14444444-4", email="sup@fyag.cl", nombre_completo="Supervisor 1", rol=self.rol_sup
        )
        self.otro_supervisor = Usuario.objects.create_user(
            rut="15555555-5", email="sup2@fyag.cl", nombre_completo="Supervisor 2", rol=self.rol_sup
        )
        self.tecnico = Usuario.objects.create_user(
            rut="16666666-6", email="tec@fyag.cl", nombre_completo="Técnico Terreno", rol=self.rol_tecnico
        )
        self.consulta = Usuario.objects.create_user(
            rut="17777777-7", email="auditor@fyag.cl", nombre_completo="Perfil Consulta", rol=self.rol_consulta
        )

        self.cliente = Cliente.objects.create(
            rut="77111222-6",
            razon_social="Agrocomercial San Pedro SpA",
            giro="Packing fruta",
            direccion="Camino a Pinto Km 12",
            region="Ñuble",
            comuna="Coihueco",
            ciudad="Chillán",
            representante_legal_nombre="Roberto Alarcón",
            representante_legal_rut="10222333-0",
        )
        self.categoria = Categoria.objects.create(nombre="Refrigeración", codigo_prefijo="REF")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="VAL-DANFOSS-01",
            nombre="Válvula Expansión",
            ubicacion_bodega="Estante A-01",
            stock_fisico=Decimal("10.00"),
            costo_promedio_pmp=Decimal("50000.00"),
            precio_lista=Decimal("75000.00"),
        )
        self.obra = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            codigo_obra="OB-2026-100",
            nombre_proyecto="Cámara Frigorífica Sur",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("1000000.00"),
        )

    def _cliente_como(self, usuario) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=usuario)
        return client

    def test_cp_rn07_bloquea_finalizar_sin_requisitos_y_permite_cuando_cumple(self):
        client = self._cliente_como(self.supervisor)
        url_estado = reverse("obras-cambiar-estado", kwargs={"id_obra": self.obra.pk})

        # Sin técnico, horas, costos ni firma: debe rechazar con 400
        resp_fail = client.post(
            url_estado,
            {"status": "FINALIZADA", "reason": "Intento de cierre prematuro"},
            format="json",
        )
        self.assertEqual(resp_fail.status_code, 400)
        self.assertIn("requisitos_faltantes", resp_fail.json())

        # Completamos técnico, horas-hombre y costo real mediante despacho
        client.patch(
            reverse("obras-detalle", kwargs={"id_obra": self.obra.pk}),
            {"technicianId": self.tecnico.pk, "manHours": "12.50"},
            format="json",
        )
        ejecutar_despacho_seguro_a_obra(
            usuario=self.bodega,
            id_obra=self.obra.pk,
            id_articulo=self.articulo.pk,
            cantidad=Decimal("2.00"),
        )

        # Con firma digital simulada en BD: debe aprobar el cierre
        with patch("app_obras.services.obra_tiene_hoja_firmada", return_value=True), patch(
            "app_obras.serializers.obra_tiene_hoja_firmada", return_value=True
        ):
            resp_ok = client.post(
                url_estado,
                {"status": "FINALIZADA", "reason": "Cierre validado con recepción conforme"},
                format="json",
            )
        self.assertEqual(resp_ok.status_code, 200)
        data = resp_ok.json()
        self.assertEqual(data["status"], "FINALIZADA")
        self.assertEqual(Decimal(str(data["actualCost"])), Decimal("100000.00"))
        self.assertEqual(data["budgetSemaphore"], "VERDE")
        self.assertTrue(HistorialEstadoObra.objects.filter(obra=self.obra, estado_nuevo="FINALIZADA").exists())
        self.assertTrue(BitacoraAuditoria.objects.filter(accion="CAMBIO_ESTADO_OBRA").exists())

    def test_cp_rn08_y_rn10_rechaza_transiciones_invalidas_y_restringe_reapertura(self):
        sup_client = self._cliente_como(self.supervisor)
        admin_client = self._cliente_como(self.admin)
        url_estado = reverse("obras-cambiar-estado", kwargs={"id_obra": self.obra.pk})

        # Suspender y rechazar paso directo SUSPENDIDA -> FINALIZADA
        self.assertEqual(
            sup_client.post(url_estado, {"status": "SUSPENDIDA", "reason": "Espera repuesto"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            sup_client.post(url_estado, {"status": "FINALIZADA", "reason": "Salto ilegal"}, format="json").status_code,
            400,
        )

        # Cancelar (sin egresos) -> RN-10: supervisor no puede reabrir, admin sí
        self.assertEqual(
            sup_client.post(url_estado, {"status": "CANCELADA", "reason": "Cliente desistió"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            sup_client.post(url_estado, {"status": "EN_PROCESO", "reason": "Reabrir"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            sup_client.patch(
                reverse("obras-detalle", kwargs={"id_obra": self.obra.pk}),
                {"manHours": "5.00"},
                format="json",
            ).status_code,
            400,
        )
        self.assertEqual(
            admin_client.post(url_estado, {"status": "EN_PROCESO", "reason": "Reactivación autorizada"}, format="json").status_code,
            200,
        )

    def test_cp_rn09_bloquea_cancelar_con_materiales_pendientes_y_permite_tras_reversa(self):
        ejecutar_despacho_seguro_a_obra(
            usuario=self.bodega,
            id_obra=self.obra.pk,
            id_articulo=self.articulo.pk,
            cantidad=Decimal("3.00"),
        )
        sup_client = self._cliente_como(self.supervisor)
        url_estado = reverse("obras-cambiar-estado", kwargs={"id_obra": self.obra.pk})

        resp_bloqueado = sup_client.post(
            url_estado,
            {"status": "CANCELADA", "reason": "Cancelación sin devolver stock"},
            format="json",
        )
        self.assertEqual(resp_bloqueado.status_code, 400)

        # Registramos movimiento compensatorio REVERSA en Cardex
        MovimientoCardex.objects.create(
            articulo=self.articulo,
            usuario=self.admin,
            obra=self.obra,
            tipo_movimiento="REVERSA",
            cantidad=Decimal("3.00"),
            saldo_stock_resultante=Decimal("10.00"),
            costo_pmp_momento=self.articulo.costo_promedio_pmp,
            precio_lista_momento=self.articulo.precio_lista,
        )
        resp_ok = sup_client.post(
            url_estado,
            {"status": "CANCELADA", "reason": "Stock devuelto a bodega"},
            format="json",
        )
        self.assertEqual(resp_ok.status_code, 200)

    def test_rbac_consulta_bodega_y_supervisor_ajeno(self):
        # Perfil Consulta puede leer pero no mutar
        consulta_client = self._cliente_como(self.consulta)
        self.assertEqual(consulta_client.get(reverse("obras-detalle", kwargs={"id_obra": self.obra.pk})).status_code, 200)
        self.assertEqual(consulta_client.get(reverse("obras-historial", kwargs={"id_obra": self.obra.pk})).status_code, 200)
        self.assertEqual(
            consulta_client.patch(
                reverse("obras-detalle", kwargs={"id_obra": self.obra.pk}),
                {"location": "Otra planta"},
                format="json",
            ).status_code,
            403,
        )

        # Bodega ve obra en proceso pero con campos financieros ocultos
        bodega_client = self._cliente_como(self.bodega)
        resp_bodega = bodega_client.get(reverse("obras-detalle", kwargs={"id_obra": self.obra.pk}))
        self.assertEqual(resp_bodega.status_code, 200)
        self.assertIsNone(resp_bodega.json()["budget"])
        self.assertIsNone(resp_bodega.json()["actualCost"])

        # Otro supervisor no puede ver ni cambiar estado de obra ajena
        otro_client = self._cliente_como(self.otro_supervisor)
        self.assertEqual(otro_client.get(reverse("obras-detalle", kwargs={"id_obra": self.obra.pk})).status_code, 403)

        # Finanzas sí puede actualizar presupuesto, Supervisor no
        fin_client = self._cliente_como(self.finanzas)
        self.assertEqual(
            fin_client.patch(
                reverse("obras-detalle", kwargs={"id_obra": self.obra.pk}),
                {"budget": "1500000.00"},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(EgresoObra.objects.filter(obra=self.obra).count(), 0)

    def test_patch_planifica_fechas_y_el_detalle_las_expone(self):
        client = self._cliente_como(self.supervisor)
        url = reverse("obras-detalle", kwargs={"id_obra": self.obra.pk})

        resp = client.patch(
            url,
            {"startDate": "2026-03-02", "estimatedEndDate": "2026-04-15"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["startDate"], "2026-03-02")
        self.assertEqual(resp.json()["estimatedEndDate"], "2026-04-15")

        self.obra.refresh_from_db()
        self.assertEqual(self.obra.fecha_inicio.isoformat(), "2026-03-02")
        self.assertEqual(self.obra.fecha_estimada_termino.isoformat(), "2026-04-15")

        detalle = client.get(url).json()
        self.assertEqual(detalle["startDate"], "2026-03-02")
        self.assertEqual(detalle["estimatedEndDate"], "2026-04-15")

    def test_rechaza_fecha_estimada_anterior_al_inicio(self):
        client = self._cliente_como(self.supervisor)
        url = reverse("obras-detalle", kwargs={"id_obra": self.obra.pk})

        resp = client.patch(
            url,
            {"startDate": "2026-04-15", "estimatedEndDate": "2026-03-02"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("estimatedEndDate", resp.json())
        self.obra.refresh_from_db()
        self.assertIsNone(self.obra.fecha_inicio)

    def test_rechaza_estimada_previa_al_guardar_solo_el_inicio(self):
        client = self._cliente_como(self.supervisor)
        url = reverse("obras-detalle", kwargs={"id_obra": self.obra.pk})
        self.assertEqual(
            client.patch(
                url,
                {"startDate": "2026-03-02", "estimatedEndDate": "2026-04-15"},
                format="json",
            ).status_code,
            200,
        )

        # Solo el inicio, posterior al término ya guardado: debe rechazarse.
        resp = client.patch(url, {"startDate": "2026-05-01"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("estimatedEndDate", resp.json())
        self.obra.refresh_from_db()
        self.assertEqual(self.obra.fecha_inicio.isoformat(), "2026-03-02")


class BloqueoPesimistaObraTests(TestCase):
    """
    Regresión del fallo PostgreSQL al editar o cambiar estado de una obra con
    técnico responsable nulo: `tecnico_responsable` es nullable, así que
    `select_related` produce un LEFT OUTER JOIN y un `FOR UPDATE` global falla
    con "FOR UPDATE cannot be applied to the nullable side of an outer join".
    El bloqueo debe limitarse a la fila de `obras`.
    """

    def test_for_update_se_limita_a_la_fila_de_obra(self):
        qs = _obras_con_bloqueo_pesimista()
        self.assertTrue(qs.query.select_for_update)
        self.assertEqual(qs.query.select_for_update_of, ("self",))
