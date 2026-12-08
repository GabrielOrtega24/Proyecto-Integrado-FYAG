"""
Pruebas del módulo de Presupuestos (`app_presupuestos`, CU-10):
- Creación en BORRADOR con código autogenerado y bitácora.
- Emisión (BORRADOR -> PENDIENTE) bajo RBAC.
- Resolución (PENDIENTE -> APROBADO/RECHAZADO) exclusiva del Administrador General.
- Inmutabilidad de estados finales, edición de borrador y prohibición de DELETE.
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
)
from app_maestros.models import Cliente

from .models import Presupuesto


class PresupuestoFlujoTests(TestCase):
    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        self.rol_supervisor = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        self.admin = Usuario.objects.create_user(
            rut="20000001-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.finanzas = Usuario.objects.create_user(
            rut="20000002-2", email="finanzas@fyag.cl", nombre_completo="Finanzas", rol=self.rol_finanzas
        )
        self.supervisor = Usuario.objects.create_user(
            rut="20000003-3", email="sup@fyag.cl", nombre_completo="Supervisor", rol=self.rol_supervisor
        )
        self.consulta = Usuario.objects.create_user(
            rut="20000004-4", email="consulta@fyag.cl", nombre_completo="Consulta", rol=self.rol_consulta
        )

        self.cliente = Cliente.objects.create(
            rut="90111222-6",
            razon_social="Agroindustrial del Sur SpA",
            giro="Packing fruta",
            direccion="Camino a Pinto Km 12",
            region="Ñuble",
            comuna="Coihueco",
            ciudad="Chillán",
            representante_legal_nombre="Roberto Alarcón",
            representante_legal_rut="10222333-0",
        )

        self.client = APIClient()

    # --- helpers ---------------------------------------------------------

    def _payload(self, **overrides):
        data = {
            "cliente": self.cliente.id_cliente,
            "monto_estimado_neto": "1000000.00",
            "margen_esperado_pct": "25.00",
            "observaciones": "Presupuesto de prueba",
        }
        data.update(overrides)
        return data

    def _crear(self, usuario, **overrides):
        self.client.force_authenticate(user=usuario)
        return self.client.post(
            reverse("presupuestos-lista"), self._payload(**overrides), format="json"
        )

    def _emitir(self, usuario, id_presupuesto):
        self.client.force_authenticate(user=usuario)
        return self.client.post(reverse("presupuestos-emitir", args=[id_presupuesto]))

    def _resolver(self, usuario, id_presupuesto, **body):
        self.client.force_authenticate(user=usuario)
        return self.client.post(
            reverse("presupuestos-resolver", args=[id_presupuesto]), body, format="json"
        )

    def _presupuesto_pendiente(self):
        resp = self._crear(self.finanzas)
        self.assertEqual(resp.status_code, 201)
        id_presupuesto = resp.json()["id_presupuesto"]
        emit = self._emitir(self.finanzas, id_presupuesto)
        self.assertEqual(emit.status_code, 200)
        return id_presupuesto

    # --- creación --------------------------------------------------------

    def test_creacion_genera_borrador_con_codigo_autogenerado(self):
        resp = self._crear(self.finanzas)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["estado"], "BORRADOR")
        self.assertRegex(data["codigo_presupuesto"], r"^PRES-\d{4}-\d{4}$")
        self.assertEqual(data["cliente_id"], self.cliente.id_cliente)
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                entidad_afectada="presupuestos", accion="CREAR_PRESUPUESTO"
            ).exists()
        )

    def test_margen_fuera_de_rango_rechazado(self):
        resp = self._crear(self.finanzas, margen_esperado_pct="150.00")
        self.assertEqual(resp.status_code, 400)

    def test_cliente_inactivo_rechazado(self):
        cliente_inactivo = Cliente.objects.create(
            rut="90222333-7",
            razon_social="Cliente Inactivo SpA",
            giro="Servicios",
            direccion="Calle 1",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
            representante_legal_nombre="Ana Pérez",
            representante_legal_rut="11222333-1",
            activo=False,
        )
        resp = self._crear(self.finanzas, cliente=cliente_inactivo.id_cliente)
        self.assertEqual(resp.status_code, 400)

    def test_perfil_consulta_no_puede_crear(self):
        resp = self._crear(self.consulta)
        self.assertEqual(resp.status_code, 403)

    # --- emisión ---------------------------------------------------------

    def test_emitir_borrador_a_pendiente(self):
        id_presupuesto = self._crear(self.finanzas).json()["id_presupuesto"]
        resp = self._emitir(self.finanzas, id_presupuesto)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["estado"], "PENDIENTE")

    def test_supervisor_no_puede_emitir(self):
        id_presupuesto = self._crear(self.finanzas).json()["id_presupuesto"]
        resp = self._emitir(self.supervisor, id_presupuesto)
        self.assertEqual(resp.status_code, 403)

    def test_no_se_puede_emitir_un_presupuesto_no_borrador(self):
        id_presupuesto = self._presupuesto_pendiente()
        resp = self._emitir(self.finanzas, id_presupuesto)
        self.assertEqual(resp.status_code, 400)

    # --- resolución ------------------------------------------------------

    def test_admin_aprueba_pendiente(self):
        id_presupuesto = self._presupuesto_pendiente()
        resp = self._resolver(
            self.admin, id_presupuesto, estado="APROBADO", motivo="Cumple requisitos comerciales"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["estado"], "APROBADO")
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                entidad_afectada="presupuestos", accion="RESOLVER_PRESUPUESTO"
            ).exists()
        )

    def test_finanzas_no_puede_resolver(self):
        id_presupuesto = self._presupuesto_pendiente()
        resp = self._resolver(
            self.finanzas, id_presupuesto, estado="APROBADO", motivo="Intento indebido"
        )
        self.assertEqual(resp.status_code, 403)

    def test_resolver_sin_motivo_rechazado(self):
        id_presupuesto = self._presupuesto_pendiente()
        resp = self._resolver(self.admin, id_presupuesto, estado="APROBADO")
        self.assertEqual(resp.status_code, 400)

    def test_no_se_puede_resolver_sin_emitir(self):
        id_presupuesto = self._crear(self.finanzas).json()["id_presupuesto"]
        resp = self._resolver(
            self.admin, id_presupuesto, estado="RECHAZADO", motivo="Sin emisión previa"
        )
        self.assertEqual(resp.status_code, 400)

    # --- inmutabilidad y edición ----------------------------------------

    def test_estado_final_no_se_puede_editar(self):
        id_presupuesto = self._presupuesto_pendiente()
        self._resolver(self.admin, id_presupuesto, estado="APROBADO", motivo="Aprobado")
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.patch(
            reverse("presupuestos-detalle", args=[id_presupuesto]),
            {"monto_estimado_neto": "2000000.00"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_patch_edita_borrador(self):
        id_presupuesto = self._crear(self.finanzas).json()["id_presupuesto"]
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.patch(
            reverse("presupuestos-detalle", args=[id_presupuesto]),
            {"monto_estimado_neto": "1500000.00"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["monto_estimado_neto"], "1500000.00")

    def test_delete_prohibido(self):
        id_presupuesto = self._crear(self.finanzas).json()["id_presupuesto"]
        self.client.force_authenticate(user=self.admin)
        resp = self.client.delete(reverse("presupuestos-detalle", args=[id_presupuesto]))
        self.assertEqual(resp.status_code, 403)

    def test_listado_filtra_por_estado(self):
        self._crear(self.finanzas)
        self._presupuesto_pendiente()
        self.client.force_authenticate(user=self.finanzas)
        resp = self.client.get(reverse("presupuestos-lista"), {"status": "PENDIENTE"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(all(item["estado"] == "PENDIENTE" for item in body))
        self.assertEqual(len(body), 1)
