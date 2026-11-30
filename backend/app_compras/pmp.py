from decimal import Decimal


# Calcula el nuevo PMP al incorporar una compra al stock actual.
def calcular_pmp(
    stock_actual: Decimal,
    pmp_actual: Decimal,
    cantidad_ingresada: Decimal,
    costo_unitario_efectivo: Decimal,
) -> Decimal:
    if not stock_actual.is_finite() or stock_actual < 0:
        raise ValueError("El stock actual debe ser finito y no negativo.")
    if not pmp_actual.is_finite() or pmp_actual < 0:
        raise ValueError("El PMP actual debe ser finito y no negativo.")
    if not cantidad_ingresada.is_finite() or cantidad_ingresada <= 0:
        raise ValueError("La cantidad ingresada debe ser finita y mayor que cero.")
    if not costo_unitario_efectivo.is_finite() or costo_unitario_efectivo < 0:
        raise ValueError("El costo unitario efectivo debe ser finito y no negativo.")

    valor_stock_actual = stock_actual * pmp_actual
    valor_compra = cantidad_ingresada * costo_unitario_efectivo
    stock_total = stock_actual + cantidad_ingresada

    return (valor_stock_actual + valor_compra) / stock_total
