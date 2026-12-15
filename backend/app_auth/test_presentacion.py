from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Rol, Usuario
from .permissions import ROL_ADMIN_GENERAL, ROL_BODEGA
from .presentacion import CUENTAS_PRESENTACION


@override_settings(DEBUG=True, FYAG_PRESENTATION_ENABLED=True)
class PresentacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        admin_role = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=100)
        warehouse_role = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=40)
        cls.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@example.test", nombre_completo="Administración", rol=admin_role,
        )
        cls.warehouse = Usuario.objects.create_user(
            rut=CUENTAS_PRESENTACION[ROL_BODEGA], email="bodega@example.test",
            nombre_completo="Bodega", rol=warehouse_role,
        )

    def setUp(self):
        self.api = APIClient()
        self.url = reverse("auth-presentacion")

    @override_settings(DEBUG=False)
    def test_produccion_desactiva_selector(self):
        self.api.force_authenticate(self.admin)
        self.assertEqual(self.api.get(self.url).status_code, 404)

    def test_solo_administracion_puede_cambiar(self):
        self.assertEqual(self.api.get(self.url).status_code, 401)
        self.api.force_authenticate(self.warehouse)
        self.assertEqual(self.api.post(self.url, {"rol": ROL_BODEGA}, format="json").status_code, 403)

    def test_entrega_solo_acceso_de_la_cuenta_elegida(self):
        self.api.force_authenticate(self.admin)
        self.assertEqual(self.api.get(self.url).data, {"roles": [ROL_BODEGA]})
        response = self.api.post(self.url, {"rol": ROL_BODEGA}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("refresh", response.data)
        selected = APIClient()
        selected.credentials(HTTP_AUTHORIZATION="Bearer " + response.data["access"])
        self.assertEqual(selected.get(reverse("auth-me")).data["rol"], ROL_BODEGA)
        self.assertEqual(selected.get(self.url).status_code, 403)

    def test_excluye_cuentas_inactivas(self):
        Usuario.objects.filter(pk=self.warehouse.pk).update(activo=False)
        self.api.force_authenticate(self.admin)
        self.assertEqual(self.api.get(self.url).data, {"roles": []})
        self.assertEqual(self.api.post(self.url, {"rol": ROL_BODEGA}, format="json").status_code, 404)
