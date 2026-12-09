from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_BODEGA, ROL_FINANZAS

from .models import Cliente, Contacto, Proveedor


class ContactosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        rol = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=5)
        cls.finanzas = Usuario.objects.create_user(
            rut="12345678-5", email="finanzas@example.test", nombre_completo="Finanzas", rol=rol,
        )
        cls.bodega = Usuario.objects.create_user(
            rut="11111111-1", email="bodega@example.test", nombre_completo="Bodega",
            rol=Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=3),
        )
        datos = {
            "razon_social": "Refrigeración Sur", "giro": "Servicios", "direccion": "Calle 1",
            "region": "Ñuble", "comuna": "Chillán", "ciudad": "Chillán",
        }
        cls.cliente = Cliente.objects.create(
            **datos, rut="76123456-0",
            representante_legal_nombre="Ana", representante_legal_rut="12345678-5",
        )
        cls.proveedor = Proveedor.objects.create(**datos, rut="81111222-6")

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.finanzas)
        self.lista = reverse("maestros-contactos")
        self.datos = {
            "tipo_contacto": "FINANZAS", "nombre_contacto": "Ana",
            "cargo": "Encargada", "email": "ana@example.test", "rut_contacto": "12.345.678-5",
        }

    def crear(self, **campos):
        return self.api.post(self.lista, {**self.datos, **campos}, format="json")

    def test_asocia_contactos_y_conserva_la_bitacora_al_inactivar(self):
        uno = self.crear(id_cliente=self.cliente.pk, es_principal=True)
        dos = self.crear(id_proveedor=self.proveedor.pk, es_principal=True)
        self.assertEqual(uno.status_code, 201, uno.data)
        self.assertEqual(dos.status_code, 201, dos.data)
        self.assertEqual(uno.data["rut_contacto"], "12345678-5")
        detalle = reverse("maestros-contacto", args=[uno.data["id_contacto"]])
        filtrados = self.api.get(self.lista, {"id_cliente": self.cliente.pk})
        self.assertEqual(filtrados.data["count"], 1)
        self.assertEqual(self.api.patch(detalle, {"activo": False}).status_code, 200)
        contacto = Contacto.objects.get(pk=uno.data["id_contacto"])
        self.assertFalse(contacto.activo)
        self.assertFalse(contacto.es_principal)
        self.assertEqual(
            BitacoraAuditoria.objects.filter(entidad_afectada="contactos").count(), 3,
        )

    def test_valida_entidad_exclusiva_rol_y_un_principal_activo(self):
        self.assertEqual(self.crear().status_code, 400)
        self.assertEqual(self.crear(id_cliente=self.cliente.pk, id_proveedor=self.proveedor.pk).status_code, 400)
        alta = self.crear(id_cliente=self.cliente.pk, es_principal=True)
        self.assertEqual(alta.status_code, 201)
        self.assertEqual(self.crear(id_cliente=self.cliente.pk, es_principal=True).status_code, 400)
        detalle = reverse("maestros-contacto", args=[alta.data["id_contacto"]])
        cambio = self.api.patch(
            detalle, {"id_cliente": None, "id_proveedor": self.proveedor.pk}, format="json",
        )
        self.assertEqual(cambio.status_code, 400)
        self.api.force_authenticate(user=self.bodega)
        self.assertEqual(self.api.get(detalle).status_code, 403)
