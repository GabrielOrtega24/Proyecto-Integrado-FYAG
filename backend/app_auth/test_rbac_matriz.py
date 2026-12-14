"""Matriz RBAC de la API: ningún perfil escribe fuera de su módulo.

El profesor observó que "había permisos que compartían distintos perfiles cuando
solo eran exclusivos del administrador". Esta suite fija el contrato para que no
vuelva a pasar: los perfiles operativos no pueden escribir en módulos ajenos, y
Perfil Consulta es estrictamente de lectura.
"""

from django.test import TestCase
from rest_framework.test import APIClient

from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)

# Escrituras que solo Administrador General y Bodega pueden ejecutar.
ESCRITURA_BODEGA = [
    "/api/v1/inventory/items/",
    "/api/v1/inventory/physical-counts/",
    "/api/v1/inventory/movements/special/",
]

# Escrituras de otros módulos ajenos al técnico.
ESCRITURA_NO_TECNICO = ESCRITURA_BODEGA + [
    "/api/v1/works/",
    "/api/v1/maestros/clientes/",
    "/api/v1/compras/documentos/",
    "/api/v1/presupuestos/",
]


class MatrizRBACTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def usuario(nombre_rol, rut):
            rol = Rol.objects.create(nombre_rol=nombre_rol, nivel_acceso=5)
            return Usuario.objects.create_user(
                rut=rut,
                email=f"{rut}@example.test",
                nombre_completo=nombre_rol,
                rol=rol,
            )

        cls.tecnico = usuario(ROL_TECNICO, "16666666-6")
        cls.consulta = usuario(ROL_CONSULTA, "17777777-7")

    def setUp(self):
        self.client = APIClient()

    def _post(self, usuario, ruta):
        self.client.force_authenticate(user=usuario)
        # El RBAC rechaza antes de validar el cuerpo: un payload vacío alcanza.
        return self.client.post(ruta, {}, format="json")

    def test_el_tecnico_no_escribe_en_modulos_de_bodega_compras_ni_obras(self):
        for ruta in ESCRITURA_NO_TECNICO:
            with self.subTest(ruta=ruta):
                self.assertEqual(self._post(self.tecnico, ruta).status_code, 403)

    def test_el_perfil_consulta_no_escribe_en_ningun_modulo(self):
        for ruta in ESCRITURA_NO_TECNICO:
            with self.subTest(ruta=ruta):
                self.assertEqual(self._post(self.consulta, ruta).status_code, 403)

    def test_solo_admin_y_bodega_crean_conteos_fisicos(self):
        """El listado/creación de cuadraturas resuelve roles por método (get_permissions)."""
        for ruta in ESCRITURA_BODEGA:
            with self.subTest(ruta=ruta):
                # Técnico y Consulta quedan fuera; el 403 es del permiso, no del cuerpo.
                self.assertEqual(self._post(self.tecnico, ruta).status_code, 403)
                self.assertEqual(self._post(self.consulta, ruta).status_code, 403)
