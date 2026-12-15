"""Regresión CU-15 derivada de la verificación independiente (Risk item 2).

Cubre el bloqueo detectado (texto libre con markup rompía el PDF), la matriz
RBAC completa, los content-types, resultados vacíos, el resumen decimal, los
rangos de fecha inclusivos, el filtro por SKU y la consistencia del conteo de
hojas de servicio entre secciones.
"""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from django.utils import timezone
from openpyxl import load_workbook

from app_obras.models import Obra
from app_presupuestos.models import Pago
from app_terreno.models import HojaServicio

from app_reportes.test_reportes import ReportesBaseTests, url


def _flat_xlsx(content, sheet=None):
    wb = load_workbook(BytesIO(content))
    ws = wb[sheet] if sheet else wb.active
    return " ".join(
        str(c) for row in ws.iter_rows(values_only=True) for c in row if c is not None
    )


class PDFEscapingTests(ReportesBaseTests):
    """S2/S4: texto libre con markup no debe romper el PDF (500)."""

    def test_pdf_con_nombre_de_obra_tipo_tag(self):
        self.client.force_authenticate(user=self.admin)
        Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.admin,
            codigo_obra="OB-TAG",
            nombre_proyecto="Obra <A> & Cia",
            ubicacion_planta="Chillan",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            fecha_creacion=date(2026, 1, 10),
            presupuesto_asignado=Decimal("1.00"),
            costo_acumulado_real=Decimal("1.00"),
        )
        res = self.client.get(url("operativo", format="pdf"))
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertTrue(res.content.startswith(b"%PDF"))


class RBACMatrizTests(ReportesBaseTests):
    """S7/S8."""

    def test_permitidos_200(self):
        for user in (self.admin, self.finanzas, self.consulta):
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.get(url("operativo")).status_code, 200, user)

    def test_no_permitidos_403(self):
        for user in (self.tecnico, self.bodega):
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.get(url("operativo")).status_code, 403, user)

    def test_anonimo_401_y_delete_prohibido(self):
        self.assertEqual(self.client.get(url("operativo")).status_code, 401)
        self.client.force_authenticate(user=self.admin)
        res = self.client.delete(url("operativo"))
        self.assertEqual(res.status_code, 403)
        self.assertIn(b"RN-01", res.content)


class FormatoContenidoTests(ReportesBaseTests):
    """S2."""

    def test_content_types_exactos_y_default_xlsx(self):
        self.client.force_authenticate(user=self.admin)
        xlsx = self.client.get(url("operativo"))
        self.assertEqual(
            xlsx["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        pdf = self.client.get(url("operativo", format="pdf"))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_formato_invalido_400(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.get(url("operativo", format="xls")).status_code, 400
        )

    def test_fecha_no_cero_padding_400(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.get(url("operativo", format="xlsx", desde="2026-1-1")).status_code,
            400,
        )

    def test_resultado_vacio_ok_en_ambos_formatos(self):
        self.client.force_authenticate(user=self.admin)
        for fmt in ("xlsx", "pdf"):
            res = self.client.get(url("operativo", format=fmt, cliente="NO-EXISTE"))
            self.assertEqual(res.status_code, 200)
        self.assertEqual(
            self.client.get(url("mermas", format="pdf", articulo="NO-EXISTE")).status_code,
            200,
        )


class FiltrosYResumenTests(ReportesBaseTests):
    """S3/S4/S5/S6."""

    def _resumen(self):
        res = self.client.get(url("financiero", format="xlsx"))
        wb = load_workbook(BytesIO(res.content))
        return {
            row[0]: row[1]
            for row in wb["Resumen"].iter_rows(values_only=True)
            if row and row[0]
        }

    def test_resumen_decimal_sin_drift(self):
        Pago.objects.create(
            obra=self.obra,
            usuario_registro=self.finanzas,
            tipo_flujo="COBRO_CLIENTE",
            monto_pagado=Decimal("0.10"),
            fecha_pago=date(2026, 1, 12),
            medio_pago="EFECTIVO",
        )
        Pago.objects.create(
            obra=self.obra,
            usuario_registro=self.finanzas,
            tipo_flujo="COBRO_CLIENTE",
            monto_pagado=Decimal("0.20"),
            fecha_pago=date(2026, 1, 12),
            medio_pago="EFECTIVO",
        )
        self.client.force_authenticate(user=self.admin)
        vals = self._resumen()
        self.assertEqual(vals["Total ingresos (cobros a cliente)"], 500.3)
        self.assertEqual(vals["Flujo neto"], 300.3)
        self.assertEqual(vals["Cantidad de movimientos"], 4)

    def test_fechas_inclusivas_operativo_y_mermas(self):
        self.obra.fecha_creacion = date(2026, 1, 10)
        self.obra.save(update_fields=["fecha_creacion"])
        self.inventario.fecha_cierre = timezone.make_aware(datetime(2026, 1, 20, 12, 0))
        self.inventario.save(update_fields=["fecha_cierre"])
        self.client.force_authenticate(user=self.admin)
        mismo_dia = self.client.get(
            url("operativo", format="xlsx", desde="2026-01-10", hasta="2026-01-10")
        )
        self.assertIn("OB-REP-01", _flat_xlsx(mismo_dia.content, "Obras"))
        fuera = self.client.get(url("operativo", format="xlsx", desde="2026-01-11"))
        self.assertNotIn("OB-REP-01", _flat_xlsx(fuera.content, "Obras"))
        merma_dia = self.client.get(
            url("mermas", format="xlsx", desde="2026-01-20", hasta="2026-01-20")
        )
        self.assertIn("REP-01", _flat_xlsx(merma_dia.content))
        merma_fuera = self.client.get(url("mermas", format="xlsx", desde="2026-01-21"))
        self.assertNotIn("REP-01", _flat_xlsx(merma_fuera.content))

    def test_mermas_filtra_por_dia_local_en_cambio_de_dia_utc(self):
        """23:30 en Santiago del 20-ene es 02:30 UTC del 21-ene: cuenta en el 20 local."""
        self.inventario.fecha_cierre = timezone.make_aware(datetime(2026, 1, 20, 23, 30))
        self.inventario.save(update_fields=["fecha_cierre"])
        self.client.force_authenticate(user=self.admin)
        dia_local = self.client.get(
            url("mermas", format="xlsx", desde="2026-01-20", hasta="2026-01-20")
        )
        self.assertIn("REP-01", _flat_xlsx(dia_local.content))
        dia_utc = self.client.get(
            url("mermas", format="xlsx", desde="2026-01-21", hasta="2026-01-21")
        )
        self.assertNotIn("REP-01", _flat_xlsx(dia_utc.content))

    def test_mermas_filtra_por_sku(self):
        self.client.force_authenticate(user=self.admin)
        self.assertIn(
            "REP-01",
            _flat_xlsx(self.client.get(url("mermas", format="xlsx", articulo="rep-01")).content),
        )
        self.assertNotIn(
            "REP-02",
            _flat_xlsx(self.client.get(url("mermas", format="xlsx", articulo="REP-02")).content),
        )

    def test_fecha_invalida_hasta_400(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.get(url("operativo", format="xlsx", hasta="2026-02-30")).status_code,
            400,
        )


class ExcelFormulaInjectionTests(ReportesBaseTests):
    """S2: un texto que empieza con '=' se guarda como texto, no como fórmula."""

    def test_texto_con_igual_no_se_convierte_en_formula(self):
        self.client.force_authenticate(user=self.admin)
        Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.admin,
            codigo_obra="OB-FORMULA",
            nombre_proyecto="=1+1",
            ubicacion_planta="Chillan",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            fecha_creacion=date(2026, 1, 10),
        )
        res = self.client.get(url("operativo", format="xlsx"))
        wb = load_workbook(BytesIO(res.content))
        filas = list(wb["Obras"].iter_rows())
        indice = next(
            i for i, fila in enumerate(filas) if fila[0].value == "Código obra"
        )
        encabezados = [c.value for c in filas[indice]]
        columna = encabezados.index("Proyecto")
        for fila in filas[indice + 1:]:
            if fila[0].value == "OB-FORMULA":
                celda = fila[columna]
                self.assertEqual(celda.data_type, "s")
                self.assertEqual(celda.value, "=1+1")
                return
        self.fail("No se encontró la obra OB-FORMULA en el informe.")


class ConsistenciaConteoHojasTests(ReportesBaseTests):
    """S4: el conteo de hojas de la sección Obras respeta el rango de fechas."""

    def _conteo_obra(self, **params):
        res = self.client.get(url("operativo", format="xlsx", **params))
        wb = load_workbook(BytesIO(res.content))
        filas = list(wb["Obras"].iter_rows(values_only=True))
        indice = next(
            i for i, fila in enumerate(filas) if fila and fila[0] == "Código obra"
        )
        columna = list(filas[indice]).index("Hojas de servicio")
        for fila in filas[indice + 1:]:
            if fila and fila[0] == "OB-REP-01":
                return fila[columna]
        return None

    def test_conteo_hojas_respeta_rango(self):
        # La obra entra por fecha_creacion; la hoja queda fuera del rango corto.
        self.obra.fecha_creacion = date(2026, 1, 1)
        self.obra.save(update_fields=["fecha_creacion"])
        hoja = HojaServicio.objects.get(obra=self.obra)
        hoja.fecha_inicio = hoja.fecha_inicio.replace(year=2026, month=1, day=20)
        hoja.save(update_fields=["fecha_inicio"])

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self._conteo_obra(desde="2026-01-01", hasta="2026-01-10"), 0
        )
        self.assertEqual(
            self._conteo_obra(desde="2026-01-01", hasta="2026-01-31"), 1
        )
