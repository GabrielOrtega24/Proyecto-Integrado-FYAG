from decimal import Decimal
from unittest import TestCase

from .borradores import calcular_compra_afecta


def _linea(articulo, cantidad, precio, descuentos=("0", "0", "0")):
    return {
        "id_articulo": articulo,
        "cantidad": Decimal(cantidad),
        "precio_unitario_lista": Decimal(precio),
        "desc_1_pct": Decimal(descuentos[0]),
        "desc_2_pct": Decimal(descuentos[1]),
        "desc_3_pct": Decimal(descuentos[2]),
    }


class FacturaBorradorTests(TestCase):
    def test_calcula_descuentos_del_documento_y_costo_efectivo(self):
        factura = calcular_compra_afecta({
            "descuento_general_pct": Decimal("5"),
            "desc_pronto_pago_pct": Decimal("2"),
            "lineas": [
                _linea(1, "2", "50000", ("10", "5", "2")),
                _linea(2, "1", "16210"),
            ],
        })

        self.assertEqual(factura["subtotal_neto"], Decimal("100000.00"))
        self.assertEqual(factura["monto_neto_final"], Decimal("93100.00"))
        self.assertEqual(factura["monto_total"], Decimal("110789.00"))
        self.assertEqual(
            [linea["costo_unitario_tasado"] for linea in factura["lineas"]],
            [Decimal("39004.25"), Decimal("15091.51")],
        )

    def test_distribuye_el_redondeo_del_documento_entre_lineas(self):
        factura = calcular_compra_afecta({
            "descuento_general_pct": Decimal("10"),
            "desc_pronto_pago_pct": Decimal("0"),
            "lineas": [_linea(1, "1", "0.05"), _linea(2, "1", "0.05")],
        })

        costos = [linea["costo_unitario_tasado"] for linea in factura["lineas"]]
        self.assertEqual(costos, [Decimal("0.05"), Decimal("0.04")])
        self.assertEqual(sum(costos), factura["monto_neto_final"])
