"""Regresión CU-03 derivada de la verificación independiente.

Cubre lo que los 5 tests de contrato no cubrían: matriz RBAC completa, RUT con
`k` minúscula, deduplicación con ceros a la izquierda y RUT almacenado con
padding, mass assignment, IntegrityError → 400, PATCH de RUT ajeno, semántica
de auditoría sin PII y filtros.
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
    ROL_SUPERVISOR,
    ROL_TECNICO,
)

from . import clientes as cli
from .models import Cliente


def dv_de(cuerpo):
    suma, multiplo = 0, 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * multiplo
        multiplo = 2 if multiplo == 7 else multiplo + 1
    resto = 11 - (suma % 11)
    return "0" if resto == 11 else "K" if resto == 10 else str(resto)


def cuerpo_con_dv(desde, dv_buscado):
    numero = int(desde)
    for _ in range(500000):
        if dv_de(str(numero)) == dv_buscado:
            return str(numero)
        numero += 1
    raise AssertionError("No se encontró un cuerpo con el dígito verificador pedido.")


def con_puntos(cuerpo):
    if len(cuerpo) == 8:
        return "%s.%s.%s" % (cuerpo[0:2], cuerpo[2:5], cuerpo[5:])
    return "%s.%s.%s" % (cuerpo[0], cuerpo[1:4], cuerpo[4:])


class ClientesProbesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.finanzas = cls.usuario(ROL_FINANZAS, "12345678-5")
        cls.admin = cls.usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.bodega = cls.usuario(ROL_BODEGA, "13456789-9")
        cls.consulta = cls.usuario(ROL_CONSULTA, "22222222-2")
        cls.supervisor = cls.usuario(ROL_SUPERVISOR, "15555555-5")
        cls.tecnico = cls.usuario(ROL_TECNICO, "16666666-6")

    @staticmethod
    def usuario(rol, rut):
        fila = Rol.objects.create(nombre_rol=rol, nivel_acceso=5)
        return Usuario.objects.create_user(
            rut=rut, email="%s@x.test" % rut, nombre_completo=rol, rol=fila
        )

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.finanzas)
        self.lista = reverse("maestros-clientes")
        self.ficha = {
            "rut": "76.123.456-0",
            "razon_social": "Cliente Sur SpA",
            "giro": "Agroindustrial",
            "direccion": "Camino Ejemplo 1",
            "region": "Nuble",
            "comuna": "Chillan",
            "ciudad": "Chillan",
            "representante_legal_nombre": "Ana Perez",
            "representante_legal_rut": "12345678-5",
        }

    def detalle(self, pk):
        return reverse("maestros-cliente", args=[pk])

    def test_anonimo_exactamente_401(self):
        anonimo = APIClient()
        self.assertEqual(anonimo.get(self.lista).status_code, 401)
        self.assertEqual(anonimo.post(self.lista, self.ficha, format="json").status_code, 401)

    def test_roles_denegados_lectura_y_escritura(self):
        cliente = Cliente.objects.create(**self.ficha)
        for usuario in (self.bodega, self.consulta, self.supervisor, self.tecnico):
            self.api.force_authenticate(user=usuario)
            self.assertEqual(self.api.get(self.lista).status_code, 403, usuario.rol.nombre_rol)
            self.assertEqual(self.api.get(self.lista, {"search": "76"}).status_code, 403)
            self.assertEqual(
                self.api.post(
                    self.lista, {**self.ficha, "rut": "99999999-9"}, format="json"
                ).status_code,
                403,
            )
            self.assertEqual(self.api.get(self.detalle(cliente.id_cliente)).status_code, 403)
            self.assertEqual(
                self.api.patch(
                    self.detalle(cliente.id_cliente), {"activo": False}, format="json"
                ).status_code,
                403,
            )
        self.assertTrue(Cliente.objects.get(pk=cliente.pk).activo)

    def test_normalizacion_y_formatos(self):
        respuesta = self.api.post(self.lista, self.ficha, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["rut"], "76123456-0")
        for duplicado in ("76123456-0", "761234560", "76.123.456-0"):
            self.assertEqual(
                self.api.post(
                    self.lista, {**self.ficha, "rut": duplicado}, format="json"
                ).status_code,
                400,
                duplicado,
            )
        self.assertEqual(Cliente.objects.count(), 1)

    def test_minuscula_k_y_puntos(self):
        cuerpo = cuerpo_con_dv(76000000, "K")
        respuesta = self.api.post(
            self.lista, {**self.ficha, "rut": con_puntos(cuerpo) + "-k"}, format="json"
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertTrue(respuesta.data["rut"].endswith("-K"))
        self.assertEqual(
            self.api.post(
                self.lista, {**self.ficha, "rut": "%s-K" % cuerpo}, format="json"
            ).status_code,
            400,
        )

    def test_cero_izquierda_no_burla_unicidad(self):
        cuerpo7 = cuerpo_con_dv(1000000, "9")
        dv = dv_de(cuerpo7)
        self.assertEqual(
            self.api.post(
                self.lista, {**self.ficha, "rut": "%s-%s" % (cuerpo7, dv)}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            self.api.post(
                self.lista, {**self.ficha, "rut": "%s-%s" % ("0" + cuerpo7, dv)}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(Cliente.objects.count(), 1)

    def test_rut_almacenado_con_padding_no_burla_unicidad(self):
        cuerpo7 = cuerpo_con_dv(2000000, "3")
        dv = dv_de(cuerpo7)
        con_cero = "0" + cuerpo7
        Cliente.objects.create(**{**self.ficha, "rut": "%s-%s" % (con_cero, dv)})
        self.assertEqual(
            self.api.post(
                self.lista, {**self.ficha, "rut": "%s-%s" % (cuerpo7, dv)}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(Cliente.objects.count(), 1)

    def test_representante_k_minuscula_e_invalido(self):
        cuerpo = cuerpo_con_dv(15000000, "K")
        respuesta = self.api.post(
            self.lista,
            {**self.ficha, "representante_legal_rut": con_puntos(cuerpo) + "-k"},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertTrue(respuesta.data["representante_legal_rut"].endswith("-K"))
        invalido = self.api.post(
            self.lista,
            {
                **self.ficha,
                "rut": "12345678-5",
                "representante_legal_rut": "12345678-0",
            },
            format="json",
        )
        self.assertEqual(invalido.status_code, 400)
        self.assertIn("representante_legal_rut", invalido.data)

    def test_mass_assignment(self):
        Cliente.objects.create(**{**self.ficha, "rut": "33333333-3"})
        payload = {
            **self.ficha,
            "id_cliente": 999999,
            "creado_en": "2000-01-01T00:00:00Z",
            "ataque": "x",
        }
        respuesta = self.api.post(self.lista, payload, format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        cliente = Cliente.objects.get(pk=respuesta.data["id_cliente"])
        self.assertNotEqual(cliente.pk, 999999)
        self.assertGreaterEqual(cliente.creado_en.year, 2025)

        antes = cliente.creado_en
        patch = self.api.patch(
            self.detalle(cliente.pk),
            {
                "id_cliente": 1,
                "creado_en": "2000-01-01T00:00:00Z",
                "razon_social": "Nueva",
            },
            format="json",
        )
        self.assertEqual(patch.status_code, 200, patch.data)
        cliente.refresh_from_db()
        self.assertEqual(cliente.creado_en, antes)
        self.assertNotEqual(cliente.pk, 1)
        self.assertEqual(cliente.razon_social, "Nueva")

    def test_integrityerror_a_400_no_500(self):
        from unittest import mock

        with mock.patch.object(
            cli.ClienteFichaSerializer, "validate_rut", lambda self, valor: cli.normalizar_rut(valor)
        ):
            primero = self.api.post(self.lista, self.ficha, format="json")
            segundo = self.api.post(self.lista, self.ficha, format="json")
        self.assertEqual(primero.status_code, 201, primero.data)
        self.assertEqual(segundo.status_code, 400, getattr(segundo, "data", segundo.content))
        self.assertIn("rut", segundo.data)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_patch_excluye_propio(self):
        creado = self.api.post(self.lista, self.ficha, format="json")
        patch = self.api.patch(
            self.detalle(creado.data["id_cliente"]), {"rut": "76123456-0"}, format="json"
        )
        self.assertEqual(patch.status_code, 200, patch.data)
        self.assertEqual(patch.data["rut"], "76123456-0")

    def test_patch_duplicado_ajeno_y_rut_invalido(self):
        self.api.post(self.lista, self.ficha, format="json")
        segundo = self.api.post(
            self.lista, {**self.ficha, "rut": "22222222-2"}, format="json"
        )
        pk = segundo.data["id_cliente"]
        self.assertEqual(
            self.api.patch(
                self.detalle(pk), {"rut": "76.123.456-0"}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.api.patch(self.detalle(pk), {"rut": "22222222-3"}, format="json").status_code,
            400,
        )
        self.assertEqual(Cliente.objects.get(pk=pk).rut, "22222222-2")

    def test_delete_403_rn01(self):
        creado = self.api.post(self.lista, self.ficha, format="json")
        pk = creado.data["id_cliente"]
        self.api.force_authenticate(user=self.admin)
        respuesta = self.api.delete(self.detalle(pk))
        self.assertEqual(respuesta.status_code, 403, respuesta.content)
        self.assertIn("RN-01", str(respuesta.content))
        self.assertTrue(Cliente.objects.filter(pk=pk).exists())

    def test_auditoria_semantica(self):
        creado = self.api.post(self.lista, self.ficha, format="json")
        pk = creado.data["id_cliente"]
        crear = BitacoraAuditoria.objects.filter(accion="CREAR_CLIENTE")
        self.assertEqual(crear.count(), 1)
        self.assertEqual(crear.first().entidad_afectada, "clientes")
        self.assertEqual(str(crear.first().id_registro_afectado), str(pk))

        self.api.get(self.lista)
        self.api.get(self.detalle(pk))
        self.assertEqual(BitacoraAuditoria.objects.count(), 1)

        self.api.patch(self.detalle(pk), {"direccion": "Otra 9"}, format="json")
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="EDITAR_CLIENTE").count(), 1
        )
        texto = str(BitacoraAuditoria.objects.first().valor_nuevo_json)
        self.assertNotIn("76123456", texto)
        self.assertNotIn("Camino", texto)

    def test_filtros(self):
        self.api.post(self.lista, self.ficha, format="json")
        self.api.post(
            self.lista,
            {**self.ficha, "rut": "22222222-2", "razon_social": "Norte Ltda"},
            format="json",
        )
        norte = Cliente.objects.get(rut="22222222-2")
        self.api.patch(self.detalle(norte.pk), {"activo": False}, format="json")
        self.assertEqual(self.api.get(self.lista, {"activo": "true"}).data["count"], 1)
        self.assertEqual(self.api.get(self.lista, {"activo": "false"}).data["count"], 1)
        self.assertEqual(self.api.get(self.lista, {"activo": "bruto"}).status_code, 400)
        self.assertEqual(self.api.get(self.lista, {"search": "76.123.456-0"}).data["count"], 1)
        self.assertEqual(self.api.get(self.lista, {"search": "761234560"}).data["count"], 1)
        self.assertEqual(self.api.get(self.lista, {"search": "Norte"}).data["count"], 1)
        self.assertEqual(self.api.get(self.lista, {"search": "zzzz"}).data["count"], 0)

    def test_resumen_sin_representante(self):
        self.api.post(self.lista, self.ficha, format="json")
        fila = self.api.get(self.lista).data["results"][0]
        self.assertNotIn("representante_legal_rut", fila)
        self.assertNotIn("representante_legal_nombre", fila)
        self.assertIn("razon_social", fila)
