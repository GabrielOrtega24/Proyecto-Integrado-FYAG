"""
Suite de pruebas unitarias y de seguridad QA — Módulo `app_auth` (Criterio 3.1.5.9 / 3.1.5.10).
Valida RUT Módulo 11, bloqueo de HTTP DELETE (RN-01), aislamiento RBAC,
bloqueo por fuerza bruta (5 intentos) y ocultamiento de stack traces (OWASP A05).
"""

from types import SimpleNamespace
from django.test import TestCase
from rest_framework import serializers, status
from rest_framework.test import APIClient, APIRequestFactory

from .exceptions import manejador_seguro_excepciones_fyag
from .models import Rol, Usuario
from .permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_TECNICO,
)
from .validators import validar_rut_chileno


class SeguridadAuthTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.client = APIClient()
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=4)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)
        self.admin = Usuario.objects.create_user(
            rut="11111111-1",
            email="gerencia@fyag.cl",
            nombre_completo="Carlos Mendoza",
            rol=self.rol_admin,
            password="PasswordSeguro2026!",
        )
        self.tecnico = Usuario.objects.create_user(
            rut="15678901-1",
            email="jorge.munoz@fyag.cl",
            nombre_completo="Jorge Muñoz",
            rol=self.rol_tecnico,
            password="PasswordTecnico2026!",
        )
        self.consulta = Usuario.objects.create_user(
            rut="16789012-1",
            email="auditoria@fyag.cl",
            nombre_completo="Elena Fuentes",
            rol=self.rol_consulta,
            password="PasswordConsulta2026!",
        )

    def test_cp_seg_rut_modulo_11_valido_e_invalido(self):
        self.assertEqual(validar_rut_chileno("11.111.111-1"), "11111111-1")
        with self.assertRaises(serializers.ValidationError):
            validar_rut_chileno("11.111.111-9")

    def test_cp_seg_01_prohibir_borrado_fisico_bloquea_delete_incluso_admin(self):
        perm = ProhibirBorradoFisicoPermission()
        req = self.factory.delete("/api/v1/cardex/1/")
        req.user = self.admin
        self.assertFalse(perm.has_permission(req, view=None))

    def test_cp_seg_02_rbac_bloquea_tecnico_en_finanzas_y_mutacion_en_consulta(self):
        perm = RBACPorRolPermission()
        vista_finanzas = SimpleNamespace(roles_permitidos=(ROL_ADMIN_GENERAL, ROL_FINANZAS))

        req_tec = self.factory.get("/api/v1/finanzas/dashboard/")
        req_tec.user = self.tecnico
        self.assertFalse(perm.has_permission(req_tec, vista_finanzas))

        req_consulta_post = self.factory.post("/api/v1/obras/", {})
        req_consulta_post.user = self.consulta
        self.assertFalse(perm.has_permission(req_consulta_post, SimpleNamespace()))

    def test_cp_seg_03_login_jwt_enruta_automaticamente_y_bloquea_5_intentos(self):
        # 5 intentos fallidos bloquean la cuenta
        for _ in range(5):
            res_fail = self.client.post(
                "/api/v1/auth/login/",
                {"rut": "15.678.901-1", "password": "clave-incorrecta"},
                format="json",
            )
            self.assertEqual(res_fail.status_code, status.HTTP_400_BAD_REQUEST)

        # Incluso con la clave correcta, el 6to intento es rechazado por bloqueo
        res_locked = self.client.post(
            "/api/v1/auth/login/",
            {"rut": "15678901-1", "password": "PasswordTecnico2026!"},
            format="json",
        )
        self.assertEqual(res_locked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("bloqueada", str(res_locked.data).lower())

        # Login exitoso del Admin General enruta a /dashboard sin selector manual
        res_ok = self.client.post(
            "/api/v1/auth/login/",
            {"rut": "11.111.111-1", "password": "PasswordSeguro2026!"},
            format="json",
        )
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        self.assertIn("access", res_ok.data)
        self.assertEqual(res_ok.data["usuario"]["ruta_destino"], "/dashboard")

    def test_cp_seg_04_manejador_excepciones_oculta_stack_trace(self):
        resp = manejador_seguro_excepciones_fyag(RuntimeError("Falla interna simulada"), {})
        self.assertEqual(resp.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(resp.data["codigo_soporte"], "ERR-FYAG-500")
        self.assertNotIn("Falla interna simulada", str(resp.data))
