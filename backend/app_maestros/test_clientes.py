"""Contrato de CU-03: mantención de clientes (paridad con proveedores, sin contactos).

Cubre alta, edición, inactivación lógica, búsqueda por RUT, validación Módulo 11
de empresa y representante legal, unicidad, auditoría inmutable, RBAC y RN-05.
"""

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
)

from .models import Cliente


class MantencionClienteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.finanzas = cls.crear_usuario(ROL_FINANZAS, "12345678-5")
        cls.admin = cls.crear_usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.bodega = cls.crear_usuario(ROL_BODEGA, "13456789-9")
        cls.consulta = cls.crear_usuario(ROL_CONSULTA, "22222222-2")

    @staticmethod
    def crear_usuario(nombre_rol, rut):
        rol = Rol.objects.create(nombre_rol=nombre_rol, nivel_acceso=5)
        return Usuario.objects.create_user(
            rut=rut, email=f"{rut}@example.test", nombre_completo=nombre_rol, rol=rol,
        )

    def setUp(self):
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.finanzas)
        self.lista = reverse("maestros-clientes")
        self.ficha = {
            "rut": "76.123.456-0",
            "razon_social": "Cliente Sur SpA",
            "giro": "Agroindustrial",
            "direccion": "Camino Ejemplo 1",
            "region": "Ñuble",
            "comuna": "Chillán",
            "ciudad": "Chillán",
            "representante_legal_nombre": "Ana Pérez",
            "representante_legal_rut": "12345678-5",
        }

    def test_alta_edicion_e_inactivacion_con_bitacora(self):
        alta = self.cliente.post(self.lista, self.ficha, format="json")
        self.assertEqual(alta.status_code, 201, alta.data)
        self.assertEqual(alta.data["rut"], "76123456-0")
        cliente_id = alta.data["id_cliente"]
        detalle = reverse("maestros-cliente", args=[cliente_id])
        self.assertEqual(
            self.cliente.get(detalle).data["representante_legal_rut"], "12345678-5"
        )

        resumen = self.cliente.get(self.lista, {"search": "76.123.456-0"}).data["results"]
        self.assertEqual([fila["id_cliente"] for fila in resumen], [cliente_id])
        self.assertNotIn("representante_legal_rut", resumen[0])

        self.cliente.force_authenticate(user=self.admin)
        cambios = {"direccion": "Camino Nuevo 2", "activo": False}
        inactivacion = self.cliente.patch(detalle, cambios, format="json")
        self.assertEqual(inactivacion.status_code, 200)
        self.assertEqual(inactivacion.data["direccion"], cambios["direccion"])
        self.assertFalse(inactivacion.data["activo"])
        self.assertEqual(self.cliente.get(self.lista, {"activo": "true"}).data["count"], 0)
        self.assertEqual(self.cliente.get(self.lista, {"activo": "false"}).data["count"], 1)

        self.assertEqual(
            BitacoraAuditoria.objects.filter(entidad_afectada="clientes").count(), 2
        )

        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.get(self.lista).status_code, 403)
        self.assertEqual(self.cliente.get(detalle).status_code, 403)
        self.assertEqual(self.cliente.patch(detalle, {"activo": True}).status_code, 403)

        self.cliente.force_authenticate(user=self.admin)
        self.assertEqual(self.cliente.delete(detalle).status_code, 403)
        self.assertEqual(self.cliente.patch(detalle, {"activo": True}).status_code, 200)
        self.assertTrue(Cliente.objects.get(pk=cliente_id).activo)

        registro = BitacoraAuditoria.objects.get(
            accion="CREAR_CLIENTE", id_registro_afectado=str(cliente_id),
        )
        self.assertIn("razon_social", str(registro.valor_nuevo_json))

    def test_rechaza_rut_invalido_y_duplicado_con_formato_historico(self):
        invalida = {**self.ficha, "rut": "76.123.456-1"}
        self.assertEqual(
            self.cliente.post(self.lista, invalida, format="json").status_code, 400
        )
        Cliente.objects.create(**self.ficha)
        duplicada = {**self.ficha, "rut": "76123456-0"}
        respuesta = self.cliente.post(self.lista, duplicada, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("rut", respuesta.data)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_rechaza_rut_invalido_de_representante_legal(self):
        invalida = {**self.ficha, "representante_legal_rut": "12.345.678-9"}
        respuesta = self.cliente.post(self.lista, invalida, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("representante_legal_rut", respuesta.data)
        self.assertEqual(Cliente.objects.count(), 0)

    def test_representante_legal_puede_repetirse_entre_clientes(self):
        self.assertEqual(self.cliente.post(self.lista, self.ficha, format="json").status_code, 201)
        otro = {**self.ficha, "rut": "22222222-2", "razon_social": "Cliente Norte SpA"}
        self.assertEqual(self.cliente.post(self.lista, otro, format="json").status_code, 201)
        self.assertEqual(Cliente.objects.count(), 2)

    def test_consulta_solo_lectura_y_anonimo_rechazado(self):
        cliente = Cliente.objects.create(**self.ficha)
        detalle = reverse("maestros-cliente", args=[cliente.id_cliente])
        self.cliente.force_authenticate(user=self.consulta)
        self.assertEqual(self.cliente.get(self.lista).status_code, 403)
        self.assertEqual(self.cliente.get(detalle).status_code, 403)

        self.cliente.force_authenticate(user=None)
        self.assertIn(self.cliente.get(self.lista).status_code, (401, 403))
