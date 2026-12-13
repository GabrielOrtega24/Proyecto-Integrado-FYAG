"""Consulta de la Bitácora Forense (RN-06): filtros y control de acceso por rol."""

from django.urls import reverse
from rest_framework.test import APIClient
from django.test import TestCase

from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_CONSULTA

from .models import BitacoraAuditoria


class BitacoraFiltrosTests(TestCase):
    def setUp(self):
        rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)
        rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)

        self.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=rol_admin
        )
        self.consulta = Usuario.objects.create_user(
            rut="17777777-7", email="auditor@fyag.cl", nombre_completo="Perfil Consulta", rol=rol_consulta
        )
        self.bodega = Usuario.objects.create_user(
            rut="13333333-3", email="bodega@fyag.cl", nombre_completo="Bodega", rol=rol_bodega
        )

        self.entrada_obra_7 = BitacoraAuditoria.objects.create(
            usuario=self.admin,
            entidad_afectada="obras",
            id_registro_afectado="7",
            accion="ACTUALIZAR_OBRA",
            valor_anterior_json={"ubicacion_planta": "Chillán"},
            valor_nuevo_json={"ubicacion_planta": "Coihueco"},
            motivo="Corrección de ubicación",
        )
        BitacoraAuditoria.objects.create(
            usuario=self.admin,
            entidad_afectada="obras",
            id_registro_afectado="9",
            accion="CAMBIO_ESTADO_OBRA",
            valor_anterior_json={"estado_actual": "EN_PROCESO"},
            valor_nuevo_json={"estado_actual": "SUSPENDIDA"},
            motivo="Espera de repuesto",
        )
        BitacoraAuditoria.objects.create(
            usuario=self.admin,
            entidad_afectada="movimientos_cardex",
            id_registro_afectado="7",
            accion="CREAR_MOVIMIENTO",
            valor_nuevo_json={"cantidad": "2.00"},
            motivo="Despacho a obra",
        )

    def _cliente_como(self, usuario) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=usuario)
        return client

    def test_filtra_bitacora_por_registro_afectado(self):
        client = self._cliente_como(self.admin)
        url = reverse("auditoria-bitacora-list")

        resp = client.get(url, {"entidad": "obras", "id_registro_afectado": "7"})
        self.assertEqual(resp.status_code, 200)
        resultados = resp.json()["results"]
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0]["id_bitacora"], self.entrada_obra_7.pk)
        self.assertEqual(resultados[0]["accion"], "ACTUALIZAR_OBRA")

        # El perfil de consulta comparte el permiso de lectura.
        resp_consulta = self._cliente_como(self.consulta).get(
            url, {"entidad": "obras", "id_registro_afectado": "9"}
        )
        self.assertEqual(resp_consulta.status_code, 200)
        self.assertEqual(len(resp_consulta.json()["results"]), 1)

    def test_sin_filtro_de_registro_conserva_el_listado_completo(self):
        resp = self._cliente_como(self.admin).get(
            reverse("auditoria-bitacora-list"), {"entidad": "obras"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["results"]), 2)

    def test_roles_sin_permiso_no_leen_la_bitacora(self):
        resp = self._cliente_como(self.bodega).get(reverse("auditoria-bitacora-list"))
        self.assertEqual(resp.status_code, 403)
