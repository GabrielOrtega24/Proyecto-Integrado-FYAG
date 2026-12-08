"""
Tests de contrato para CU-02 (Administrar usuarios y roles).
Cubren S1-S6 de odd/tasks/cu-02-usuarios-roles.md.
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from .models import Rol, Usuario
from .permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_FINANZAS,
    ROL_TECNICO,
)

URL_USUARIOS = "/api/v1/auth/usuarios/"
URL_ROLES = "/api/v1/auth/roles/"


def url_usuario(pk):
    return f"{URL_USUARIOS}{pk}/"


class GestionUsuariosTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        self.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=4)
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
            nombre_completo="Jorge Munoz",
            rol=self.rol_tecnico,
            password="PasswordTecnico2026!",
        )
        self.inactivo = Usuario.objects.create_user(
            rut="16789012-1",
            email="inactivo@fyag.cl",
            nombre_completo="Usuario Inactivo",
            rol=self.rol_bodega,
            password="PasswordInactivo2026!",
        )
        self.inactivo.activo = False
        self.inactivo.save(update_fields=["activo"])

    # S1 -------------------------------------------------------------------
    def test_crear_usuario_valido_hashea_password_y_audita(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "22222222-2",
                "email": "nuevo@fyag.cl",
                "nombre_completo": "Nuevo Usuario",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        nuevo = Usuario.objects.get(rut="22222222-2")
        self.assertTrue(nuevo.check_password("PasswordNuevo2026!"))
        self.assertTrue(nuevo.activo)
        self.assertEqual(nuevo.rol.nombre_rol, ROL_BODEGA)
        self.assertNotIn("password", res.data)
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                entidad_afectada="usuarios", id_registro_afectado=str(nuevo.pk), accion="CREAR_USUARIO"
            ).exists()
        )

    def test_crear_rechaza_rut_invalido(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "11.111.111-9",
                "email": "malo@fyag.cl",
                "nombre_completo": "Rut Malo",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rut", res.data)

    def test_crear_rechaza_rut_duplicado(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "11111111-1",
                "email": "otro@fyag.cl",
                "nombre_completo": "Duplicado",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rut", res.data)

    def test_crear_rechaza_email_duplicado(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "22222222-2",
                "email": "gerencia@fyag.cl",
                "nombre_completo": "Email Duplicado",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", res.data)

    def test_crear_rechaza_password_debil(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "22222222-2",
                "email": "debil@fyag.cl",
                "nombre_completo": "Password Debil",
                "rol": ROL_BODEGA,
                "password": "12345678",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", res.data)

    def test_crear_rechaza_rut_con_k_intermedia_sin_500(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "1K2345678",
                "email": "kintermedia@fyag.cl",
                "nombre_completo": "K Intermedia",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, res.data)
        self.assertIn("rut", res.data)

    def test_crear_rechaza_rol_inexistente(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "22222222-2",
                "email": "rol@fyag.cl",
                "nombre_completo": "Rol Inexistente",
                "rol": "Superhacker",
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rol", res.data)

    # S2 -------------------------------------------------------------------
    def test_inactivar_usuario_logico_y_no_puede_login(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(url_usuario(self.tecnico.pk), {"activo": False}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.tecnico.refresh_from_db()
        self.assertFalse(self.tecnico.activo)

        anon = APIClient()
        login = anon.post(
            "/api/v1/auth/login/",
            {"rut": "15.678.901-1", "password": "PasswordTecnico2026!"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("desactivada", str(login.data).lower())

    def test_editar_password_actualiza_hash(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            url_usuario(self.tecnico.pk), {"password": "ClaveRotada2026!"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.tecnico.refresh_from_db()
        self.assertTrue(self.tecnico.check_password("ClaveRotada2026!"))

    def test_admin_no_puede_desactivarse_a_si_mismo(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(url_usuario(self.admin.pk), {"activo": False}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.activo)

    def test_admin_no_puede_quitarse_el_rol_admin(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(url_usuario(self.admin.pk), {"rol": ROL_TECNICO}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol.nombre_rol, ROL_ADMIN_GENERAL)

    def test_auditoria_registra_edicion(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            url_usuario(self.tecnico.pk), {"nombre_completo": "Jorge Munoz Actualizado"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                entidad_afectada="usuarios",
                id_registro_afectado=str(self.tecnico.pk),
                accion="EDITAR_USUARIO",
            ).exists()
        )

    # S3 -------------------------------------------------------------------
    def test_solo_admin_general_puede_gestionar(self):
        self.client.force_authenticate(user=self.tecnico)
        self.assertEqual(self.client.get(URL_USUARIOS).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(URL_ROLES).status_code, status.HTTP_403_FORBIDDEN)
        res = self.client.post(
            URL_USUARIOS,
            {
                "rut": "22222222-2",
                "email": "nuevo@fyag.cl",
                "nombre_completo": "X",
                "rol": ROL_BODEGA,
                "password": "PasswordNuevo2026!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    # S4 -------------------------------------------------------------------
    def test_no_permite_borrado_fisico(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.delete(url_usuario(self.tecnico.pk))
        self.assertIn(res.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_405_METHOD_NOT_ALLOWED))
        self.assertTrue(Usuario.objects.filter(pk=self.tecnico.pk).exists())

    # S6 -------------------------------------------------------------------
    def test_listar_filtra_por_activo_y_rol(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(URL_USUARIOS, {"activo": "false"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        resultados = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertEqual([u["id_usuario"] for u in resultados], [self.inactivo.pk])

        res_rol = self.client.get(URL_USUARIOS, {"rol": ROL_ADMIN_GENERAL})
        self.assertEqual(res_rol.status_code, status.HTTP_200_OK)
        resultados_rol = res_rol.data["results"] if isinstance(res_rol.data, dict) else res_rol.data
        self.assertEqual([u["id_usuario"] for u in resultados_rol], [self.admin.pk])

    def test_listar_roles_devuelve_los_roles(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(URL_ROLES)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        nombres = {r["nombre_rol"] for r in res.data}
        for esperado in (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_BODEGA, ROL_TECNICO):
            self.assertIn(esperado, nombres)

    def test_listar_roles_excluye_inactivos(self):
        Rol.objects.create(nombre_rol="Rol Inactivo", nivel_acceso=1, activo=False)
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(URL_ROLES)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        nombres = {r["nombre_rol"] for r in res.data}
        self.assertNotIn("Rol Inactivo", nombres)
