from collections.abc import Iterable, Sequence
from decimal import Decimal


# Calcula el subtotal de una línea con hasta tres descuentos.
def calcular_subtotal_linea(
    cantidad: Decimal,
    precio_unitario: Decimal,
    descuentos_pct: Sequence[Decimal] = (),
) -> Decimal:
    if not cantidad.is_finite() or cantidad <= 0:
        raise ValueError("La cantidad debe ser finita y mayor que cero.")
    if not precio_unitario.is_finite() or precio_unitario < 0:
        raise ValueError("El precio unitario debe ser finito y no negativo.")
    if len(descuentos_pct) > 3:
        raise ValueError("Una línea admite hasta tres descuentos.")

    return _aplicar_descuentos(cantidad * precio_unitario, descuentos_pct)


# Suma las líneas y aplica el descuento general y el pronto pago.
def calcular_neto_compra(
    subtotales_linea: Iterable[Decimal],
    *,
    descuento_general_pct: Decimal = Decimal("0"),
    descuento_pronto_pago_pct: Decimal = Decimal("0"),
) -> Decimal:
    subtotal_compra = Decimal("0")
    for subtotal_linea in subtotales_linea:
        if not subtotal_linea.is_finite() or subtotal_linea < 0:
            raise ValueError("Cada subtotal debe ser finito y no negativo.")
        subtotal_compra += subtotal_linea

    return _aplicar_descuentos(
        subtotal_compra, (descuento_general_pct, descuento_pronto_pago_pct)
    )


# Aplica cada descuento sobre el importe que dejó el anterior.
def _aplicar_descuentos(
    importe: Decimal, descuentos_pct: Iterable[Decimal]
) -> Decimal:
    for descuento_pct in descuentos_pct:
        if not descuento_pct.is_finite() or not 0 <= descuento_pct <= 100:
            raise ValueError("El porcentaje de descuento debe estar entre 0 y 100.")
        importe *= (100 - descuento_pct) / 100

    return importe
