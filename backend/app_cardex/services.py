"""
Servicio transaccional ACID de despacho a obra con bloqueo pesimista
`SELECT ... FOR UPDATE` (RN-14, RN-16, RN-17, RN-18) y registro en bitácora inmutable.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import ROL_SUPERVISOR
from app_maestros.models import Articulo
from app_obras.models import Obra
from .models import EgresoObra, MovimientoCardex


@transaction.atomic
def ejecutar_despacho_seguro_a_obra(
    *,
    usuario,
    id_obra: int,
    id_articulo: int,
    cantidad: Decimal,
    receptor_nombre: Optional[str] = None,
    ip_origen: Optional[str] = None,
) -> MovimientoCardex:
    """
    Despacha materiales desde bodega a una obra en estado `EN_PROCESO`:
    1) Bloquea las filas de `articulos` y `obras` con `SELECT ... FOR UPDATE` (RN-17).
    2) Impide stock negativo y rechaza obras cerradas/suspendidas/canceladas (RN-18).
    3) Guarda el costo real a PMP y, por separado, el cargo a precio de lista (RN-14).
    4) Registra Cardex inmutable, EgresoObra y Bitácora Forense en una sola transacción ACID.
    """
    try:
        cantidad = Decimal(str(cantidad)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as error:
        raise serializers.ValidationError({"cantidad": "La cantidad a despachar debe ser válida."}) from error
    if not cantidad.is_finite() or cantidad <= 0:
        raise serializers.ValidationError({"cantidad": "La cantidad a despachar debe ser mayor a cero."})

    try:
        articulo = Articulo.objects.select_for_update().get(pk=id_articulo, activo=True)
    except Articulo.DoesNotExist as error:
        raise NotFound("Artículo inexistente o inactivo.") from error
    try:
        obra = Obra.objects.select_for_update().get(pk=id_obra)
    except Obra.DoesNotExist as error:
        raise NotFound("La obra no existe.") from error
    if usuario.rol.nombre_rol == ROL_SUPERVISOR and obra.supervisor_id != usuario.pk:
        raise PermissionDenied("El supervisor solo puede despachar a sus propias obras.")

    if obra.estado_actual != "EN_PROCESO":
        raise serializers.ValidationError(
            f"RN-18: Solo se permite despachar materiales a obras en estado EN_PROCESO (estado actual: {obra.estado_actual})."
        )

    stock_anterior = articulo.stock_fisico
    if articulo.stock_disponible < cantidad:
        raise serializers.ValidationError(
            f"RN-17: Stock insuficiente para {articulo.codigo_sku}. Disponible: {articulo.stock_disponible}."
        )

    nuevo_stock = (articulo.stock_fisico - cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    costo_bodega_pmp = (cantidad * articulo.costo_promedio_pmp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    valor_obra_lista = (cantidad * articulo.precio_lista).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    articulo.stock_fisico = nuevo_stock
    articulo.save(update_fields=["stock_fisico"])

    costo_obra_anterior = obra.costo_acumulado_real
    obra.costo_acumulado_real = costo_obra_anterior + costo_bodega_pmp
    obra.save(update_fields=["costo_acumulado_real"])

    movimiento = MovimientoCardex.objects.create(
        articulo=articulo,
        usuario=usuario,
        obra=obra,
        tipo_movimiento="EGRESO_OBRA",
        cantidad=-cantidad,
        saldo_stock_resultante=nuevo_stock,
        costo_pmp_momento=articulo.costo_promedio_pmp,
        precio_lista_momento=articulo.precio_lista,
        observaciones=f"Despacho seguro a obra {obra.codigo_obra}",
    )

    EgresoObra.objects.create(
        obra=obra,
        movimiento=movimiento,
        articulo=articulo,
        cantidad_despachada=cantidad,
        costo_imputado_pmp=costo_bodega_pmp,
        valor_imputado_lista=valor_obra_lista,
        receptor_nombre=receptor_nombre,
    )

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="movimientos_cardex",
        id_registro_afectado=movimiento.id_movimiento,
        accion="EGRESO_OBRA",
        valor_anterior={
            "stock_fisico": str(stock_anterior),
            "costo_acumulado_real": str(costo_obra_anterior),
        },
        valor_nuevo={
            "stock_fisico": str(nuevo_stock),
            "costo_acumulado_real": str(obra.costo_acumulado_real),
            "obra": obra.codigo_obra,
            "costo_bodega_pmp": str(costo_bodega_pmp),
            "valor_obra_lista": str(valor_obra_lista),
        },
        motivo=f"Despacho de {cantidad} u. de {articulo.codigo_sku} hacia obra {obra.codigo_obra}",
        ip_origen=ip_origen,
    )

    return movimiento
