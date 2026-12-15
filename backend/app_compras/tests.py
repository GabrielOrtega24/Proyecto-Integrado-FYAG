from decimal import Decimal
from unittest import TestCase

from .descuentos import calcular_neto_compra, calcular_subtotal_linea


class DescuentosCompraTests(TestCase):
    def test_aplica_tres_descuentos_sucesivos_en_una_linea(self):
        subtotal = calcular_subtotal_linea(
            cantidad=Decimal("2"),
            precio_unitario=Decimal("50000"),
            descuentos_pct=(Decimal("10"), Decimal("5"), Decimal("2")),
        )

        self.assertEqual(subtotal, Decimal("83790"))

    def test_aplica_descuento_general_y_pronto_pago_al_subtotal(self):
        neto = calcular_neto_compra(
            (Decimal("83790"), Decimal("16210")),
            descuento_general_pct=Decimal("5"),
            descuento_pronto_pago_pct=Decimal("2"),
        )

        self.assertEqual(neto, Decimal("93100"))
