from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_FINANZAS

from .models import Proveedor


class MantencionProveedorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.finanzas = cls.crear_usuario(ROL_FINANZAS, "12345678-5")
        cls.admin = cls.crear_usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.bodega = cls.crear_usuario(ROL_BODEGA, "13456789-9")

    @staticmethod
    def crear_usuario(nombre_rol, rut):
        rol = Rol.objects.create(nombre_rol=nombre_rol, nivel_acceso=5)
        return Usuario.objects.create_user(
            rut=rut, email=f"{rut}@example.test", nombre_completo=nombre_rol, rol=rol,
        )

    def setUp(self):
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.finanzas)
        self.lista = reverse("maestros-proveedores")
        self.ficha = {
            "rut": "76.123.456-0",
            "razon_social": "Proveedor Sur",
            "giro": "Repuestos",
            "direccion": "Calle Ejemplo 1",
            "region": "Ñuble",
            "comuna": "Chillán",
            "ciudad": "Chillán",
            "numero_cuenta": "cuenta-de-prueba",
            "email_pagos": "pagos@example.test",
        }

    def test_alta_edicion_e_inactivacion_con_bitacora_sin_datos_de_pago(self):
        alta = self.cliente.post(self.lista, self.ficha, format="json")
        self.assertEqual(alta.status_code, 201)
        self.assertEqual(alta.data["rut"], "76123456-0")
        proveedor_id = alta.data["id_proveedor"]
        detalle = reverse("maestros-proveedor", args=[proveedor_id])
        self.assertEqual(self.cliente.get(detalle).data["numero_cuenta"], "cuenta-de-prueba")

        resumen = self.cliente.get(self.lista, {"search": "76.123.456-0"}).data["results"]
        self.assertEqual([fila["id_proveedor"] for fila in resumen], [proveedor_id])
        self.assertNotIn("numero_cuenta", resumen[0])
        self.assertNotIn("email_pagos", resumen[0])

        self.cliente.force_authenticate(user=self.admin)
        cambios = {"telefono": "+56421234567", "activo": False}
        inactivacion = self.cliente.patch(detalle, cambios, format="json")
        self.assertEqual(inactivacion.status_code, 200)
        self.assertEqual(inactivacion.data["telefono"], cambios["telefono"])
        self.assertFalse(inactivacion.data["activo"])
        self.assertEqual(self.cliente.get(self.lista, {"activo": "true"}).data["count"], 0)
        self.assertEqual(self.cliente.get(self.lista, {"activo": "false"}).data["count"], 1)
        self.assertEqual(self.cliente.patch(detalle, cambios, format="json").status_code, 200)
        self.assertEqual(BitacoraAuditoria.objects.filter(entidad_afectada="proveedores").count(), 2)

        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.get(self.lista).status_code, 403)
        self.assertEqual(self.cliente.get(detalle).status_code, 403)
        self.assertEqual(self.cliente.patch(detalle, {"activo": True}).status_code, 403)
        selector = reverse("compras-proveedores")
        self.assertEqual(self.cliente.get(selector).data, [])

        self.cliente.force_authenticate(user=self.admin)
        self.assertEqual(self.cliente.delete(detalle).status_code, 403)
        self.assertEqual(self.cliente.patch(detalle, {"activo": True}).status_code, 200)
        self.assertTrue(Proveedor.objects.get(pk=proveedor_id).activo)
        registro = BitacoraAuditoria.objects.get(
            accion="CREAR_PROVEEDOR", id_registro_afectado=str(proveedor_id),
        )
        self.assertNotIn("cuenta-de-prueba", str(registro.valor_nuevo_json))
        self.assertNotIn("pagos@example.test", str(registro.valor_nuevo_json))
        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.get(selector).data, [
            {"id_proveedor": proveedor_id, "razon_social": "Proveedor Sur"},
        ])

    def test_rechaza_rut_invalido_y_duplicado_con_formato_historico(self):
        invalida = {**self.ficha, "rut": "76.123.456-1"}
        self.assertEqual(self.cliente.post(self.lista, invalida, format="json").status_code, 400)
        Proveedor.objects.create(**self.ficha)
        duplicada = {**self.ficha, "rut": "76123456-0"}
        respuesta = self.cliente.post(self.lista, duplicada, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("rut", respuesta.data)
        self.assertEqual(Proveedor.objects.count(), 1)
