"""
Tests de contrato para CU-15 (informes PDF/Excel).
Cubren los 3 reportes (operativo, financiero, mermas), ambos formatos,
filtros, permisos y validaciones de entrada.
"""

from datetime import date
from decimal import Decimal
from io import BytesIO

from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_TECNICO,
)
from app_cardex.models import DetalleInventario, InventarioFisico
from app_maestros.models import Articulo, Categoria, Cliente
from app_obras.models import Obra
from app_presupuestos.models import Pago
from app_terreno.models import HojaServicio


def url(ruta, **params):
    base = f"/api/v1/reportes/{ruta}/"
    if not params:
        return base
    consulta = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{base}?{consulta}"


class ReportesBaseTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)
        self.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=4)
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)

        self.admin = Usuario.objects.create_user(
            rut="40000001-1", email="admin@r.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.finanzas = Usuario.objects.create_user(
            rut="40000002-2", email="fin@r.cl", nombre_completo="Finanzas", rol=self.rol_finanzas
        )
        self.consulta = Usuario.objects.create_user(
            rut="40000003-3", email="con@r.cl", nombre_completo="Consulta", rol=self.rol_consulta
        )
        self.tecnico = Usuario.objects.create_user(
            rut="40000004-4", email="tec@r.cl", nombre_completo="Tecnico", rol=self.rol_tecnico
        )
        self.bodega = Usuario.objects.create_user(
            rut="40000005-5", email="bod@r.cl", nombre_completo="Bodega", rol=self.rol_bodega
        )

        self.cliente = Cliente.objects.create(
            rut="81111222-6",
            razon_social="Cliente Reportes SpA",
            giro="Servicios",
            direccion="Calle 1",
            region="Nuble",
            comuna="Chillan",
            ciudad="Chillan",
            representante_legal_nombre="Ana Perez",
            representante_legal_rut="11222333-1",
        )
        self.categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria, codigo_sku="REP-01", nombre="Filtro",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
        )
        self.articulo_sin = Articulo.objects.create(
            categoria=self.categoria, codigo_sku="REP-02", nombre="Sin merma",
            ubicacion_bodega="A-2", stock_fisico=Decimal("3.00"),
        )
        self.obra = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.admin,
            codigo_obra="OB-REP-01",
            nombre_proyecto="Obra Reporte",
            ubicacion_planta="Chillan",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("1000.00"),
        )
        HojaServicio.objects.create(obra=self.obra, tecnico=self.tecnico)

        self.pago_cobro = Pago.objects.create(
            obra=self.obra, usuario_registro=self.finanzas, tipo_flujo="COBRO_CLIENTE",
            monto_pagado=Decimal("500.00"), fecha_pago=date(2026, 1, 10), medio_pago="TRANSFERENCIA",
        )
        self.pago_proveedor = Pago.objects.create(
            id_documento_compra=1, usuario_registro=self.finanzas, tipo_flujo="PAGO_PROVEEDOR",
            monto_pagado=Decimal("200.00"), fecha_pago=date(2026, 1, 11), medio_pago="TRANSFERENCIA",
        )

        self.inventario = InventarioFisico.objects.create(
            usuario_bodega=self.bodega, estado="FINALIZADO", fecha_cierre=timezone.now(),
        )
        DetalleInventario.objects.create(
            inventario=self.inventario, articulo=self.articulo,
            stock_sistema_esperado=Decimal("10.00"), stock_fisico_contado=Decimal("5.00"),
            diferencia_merma=Decimal("-5.00"),
        )
        DetalleInventario.objects.create(
            inventario=self.inventario, articulo=self.articulo_sin,
            stock_sistema_esperado=Decimal("3.00"), stock_fisico_contado=Decimal("3.00"),
            diferencia_merma=Decimal("0.00"),
        )

    def _filas_xlsx(self, response):
        wb = load_workbook(BytesIO(response.content))
        ws = wb.active
        return [[c.value for c in fila] for fila in ws.iter_rows()]

    def _valores(self, response):
        return " ".join(str(c) for fila in self._filas_xlsx(response) for c in fila if c is not None)


class ExportacionFormatosTests(ReportesBaseTests):
    def test_rentabilidad_distingue_presupuesto_costos_y_cobros(self):
        self.obra.costo_acumulado_real = Decimal("275.00")
        self.obra.save(update_fields=["costo_acumulado_real"])
        self.client.force_authenticate(user=self.finanzas)
        respuesta = self.client.get(url("rentabilidad", obra=self.obra.codigo_obra))
        self.assertEqual(respuesta.status_code, 200, respuesta.content[:200])
        fila = next(fila for fila in self._filas_xlsx(respuesta) if self.obra.codigo_obra in fila)
        self.assertEqual(fila[4:8], [1000, 275, 725, 500])

    def test_cuadratura_exporta_incluso_lineas_sin_diferencias(self):
        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.get(url("cuadraturas"))
        self.assertEqual(respuesta.status_code, 200, respuesta.content[:200])
        self.assertIn(self.articulo_sin.codigo_sku, self._valores(respuesta))
        pdf = self.client.get(url("cuadraturas", format="pdf"))
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_operativo_xlsx_devuelve_archivo(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("operativo", format="xlsx"))
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertIn("spreadsheetml", res["Content-Type"])
        self.assertIn("OB-REP-01", self._valores(res))

    def test_operativo_pdf_devuelve_archivo(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("operativo", format="pdf"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF"))

    def test_financiero_xlsx_filtra_por_tipo(self):
        self.client.force_authenticate(user=self.finanzas)
        res = self.client.get(url("financiero", format="xlsx", tipo="COBRO_CLIENTE"))
        self.assertEqual(res.status_code, 200)
        valores = self._valores(res)
        self.assertIn("Cobro a cliente", valores)
        self.assertNotIn("Pago a proveedor", valores)

    def test_mermas_xlsx_excluye_sin_diferencia(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("mermas", format="xlsx"))
        self.assertEqual(res.status_code, 200)
        valores = self._valores(res)
        self.assertIn("REP-01", valores)
        self.assertNotIn("REP-02", valores)

    def test_mermas_pdf_devuelve_archivo(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("mermas", format="pdf"))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b"%PDF"))


class ExportacionFiltrosTests(ReportesBaseTests):
    def test_operativo_filtra_por_estado(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("operativo", format="xlsx", estado="FINALIZADA"))
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("OB-REP-01", self._valores(res))

    def test_financiero_filtra_por_rango_de_fechas(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("financiero", format="xlsx", desde="2026-01-11", hasta="2026-01-11"))
        self.assertEqual(res.status_code, 200)
        valores = self._valores(res)
        self.assertIn("Pago a proveedor", valores)
        self.assertNotIn("Cobro a cliente", valores)

    def test_fecha_invalida_devuelve_400(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("operativo", format="xlsx", desde="no-es-fecha"))
        self.assertEqual(res.status_code, 400)

    def test_formato_invalido_devuelve_400(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(url("operativo", format="csv"))
        self.assertEqual(res.status_code, 400)

    def test_tipo_invalido_devuelve_400(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/v1/reportes/desconocido/")
        self.assertEqual(res.status_code, 400)


class ExportacionPermisosTests(ReportesBaseTests):
    def test_tecnico_no_puede_exportar(self):
        self.client.force_authenticate(user=self.tecnico)
        self.assertEqual(self.client.get(url("operativo", format="xlsx")).status_code, 403)

    def test_consulta_puede_exportar_solo_lectura(self):
        self.client.force_authenticate(user=self.consulta)
        self.assertEqual(self.client.get(url("operativo", format="xlsx")).status_code, 200)

    def test_anonimo_no_puede_exportar(self):
        self.assertEqual(self.client.get(url("operativo", format="xlsx")).status_code, 401)
