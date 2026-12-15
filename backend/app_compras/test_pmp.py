from decimal import Decimal
from unittest import TestCase

from .pmp import calcular_pmp


class CalculoPmpTests(TestCase):
    def test_pondera_el_stock_actual_y_la_compra(self):
        pmp = calcular_pmp(
            stock_actual=Decimal("80"),
            pmp_actual=Decimal("4100"),
            cantidad_ingresada=Decimal("120"),
            costo_unitario_efectivo=Decimal("3847.50"),
        )

        self.assertEqual(pmp, Decimal("3948.50"))

    def test_primera_compra_usa_el_costo_unitario_efectivo(self):
        pmp = calcular_pmp(
            stock_actual=Decimal("0"),
            pmp_actual=Decimal("0"),
            cantidad_ingresada=Decimal("120"),
            costo_unitario_efectivo=Decimal("3847.50"),
        )

        self.assertEqual(pmp, Decimal("3847.50"))
