"""
Servicios transaccionales ACID del Cardex Inmutable:
- Despacho seguro a obra con bloqueo pesimista `SELECT ... FOR UPDATE` (RN-14, RN-16, RN-17, RN-18).
- Solicitud y autorización de reversas (RN-01, RN-02, RN-03).
- Movimientos especiales de bodega (MERMA, USO_INTERNO, DEVOLUCION_PROVEEDOR, AJUSTE_INVENTARIO).
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

from django.db import connection, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_SUPERVISOR
from app_maestros.models import Articulo
from app_obras.models import Obra
from .models import EgresoObra, MovimientoCardex, ReversaCardex


TIPOS_MOVIMIENTO_ESPECIAL = (
    "MERMA",
    "DEVOLUCION_PROVEEDOR",
    "USO_INTERNO",
    "AJUSTE_INVENTARIO",
)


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
    comprometido_anterior = articulo.stock_comprometido
    nuevo_comprometido = max(
        Decimal("0.00"),
        (comprometido_anterior - cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    )

    articulo.stock_fisico = nuevo_stock
    articulo.stock_comprometido = nuevo_comprometido
    articulo.save(update_fields=["stock_fisico", "stock_comprometido"])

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
            "stock_comprometido": str(comprometido_anterior),
            "costo_acumulado_real": str(costo_obra_anterior),
        },
        valor_nuevo={
            "stock_fisico": str(nuevo_stock),
            "stock_comprometido": str(nuevo_comprometido),
            "costo_acumulado_real": str(obra.costo_acumulado_real),
            "obra": obra.codigo_obra,
            "costo_bodega_pmp": str(costo_bodega_pmp),
            "valor_obra_lista": str(valor_obra_lista),
        },
        motivo=f"Despacho de {cantidad} u. de {articulo.codigo_sku} hacia obra {obra.codigo_obra}",
        ip_origen=ip_origen,
    )

    return movimiento


def _validar_ingreso_sin_nota_credito(movimiento: MovimientoCardex) -> None:
    if (
        movimiento.tipo_movimiento != "INGRESO"
        or not movimiento.id_documento_compra
        or connection.vendor != "postgresql"
    ):
        return
    # Se invoca con el ingreso bloqueado, al igual que la confirmación de RN-13.
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('devoluciones_nota_credito') IS NOT NULL")
        if not cursor.fetchone()[0]:
            return
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM devoluciones_nota_credito AS d
                JOIN ingresos_linea_compra AS i ON i.id_linea_compra = d.id_linea_factura
                WHERE i.id_movimiento = %s AND d.id_movimiento_reversa IS NOT NULL
            ) OR EXISTS (
                SELECT 1 FROM documentos_compra AS n
                JOIN lineas_compra AS l USING (id_documento_compra)
                JOIN documentos_compra AS f ON f.id_documento_compra = %s
                LEFT JOIN devoluciones_nota_credito AS d ON d.id_linea_credito = l.id_linea_compra
                WHERE (n.id_documento_referencia = f.id_documento_compra
                       OR (n.id_documento_referencia IS NULL AND n.id_proveedor = f.id_proveedor))
                  AND n.tipo_doc = 'NOTA_CREDITO'
                  AND n.estado_documento = 'CONFIRMADO' AND l.id_articulo = %s
                  AND d.id_movimiento_reversa IS NULL
            )
            """,
            (movimiento.pk, movimiento.id_documento_compra, movimiento.articulo_id),
        )
        if cursor.fetchone()[0]:
            raise serializers.ValidationError(
                "El ingreso ya tiene una devolución por nota de crédito. Revisa su saldo antes de compensarlo."
            )


@transaction.atomic
def solicitar_reversa_cardex(
    *,
    usuario,
    id_movimiento_orig: int,
    motivo: str,
    ip_origen: Optional[str] = None,
) -> ReversaCardex:
    """
    Crea una solicitud de reversa pendiente de autorización (RN-02, RN-03).
    Ningún usuario borra registros; solo se solicita un movimiento compensatorio.
    """
    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise serializers.ValidationError({"motivo": "RN-02: Debe indicar el motivo obligatorio de la reversa."})

    try:
        movimiento = MovimientoCardex.objects.select_for_update(of=("self",)).select_related("articulo").get(
            pk=id_movimiento_orig
        )
    except MovimientoCardex.DoesNotExist as error:
        raise NotFound("El movimiento original de Cardex no existe.") from error

    if movimiento.tipo_movimiento == "REVERSA":
        raise serializers.ValidationError(
            {"id_movimiento_orig": "No se puede solicitar una reversa sobre un movimiento de tipo REVERSA."}
        )

    _validar_ingreso_sin_nota_credito(movimiento)
    if ReversaCardex.objects.filter(
        movimiento_original=movimiento,
        estado_reversa__in=("PENDIENTE", "APROBADA"),
    ).exists():
        raise serializers.ValidationError(
            {"id_movimiento_orig": "Este movimiento ya posee una reversa pendiente o aprobada."}
        )

    reversa = ReversaCardex.objects.create(
        movimiento_original=movimiento,
        usuario_solicitante=usuario,
        motivo_obligatorio=motivo_limpio,
        estado_reversa="PENDIENTE",
    )

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="reversas_cardex",
        id_registro_afectado=reversa.pk,
        accion="SOLICITAR_REVERSA",
        valor_nuevo={
            "id_movimiento_orig": movimiento.pk,
            "sku": movimiento.articulo.codigo_sku,
            "cantidad": str(movimiento.cantidad),
            "estado_reversa": "PENDIENTE",
        },
        motivo=motivo_limpio,
        ip_origen=ip_origen,
    )
    return reversa


@transaction.atomic
def resolver_reversa_cardex(
    *,
    admin_usuario,
    id_reversa: int,
    aprobar: bool,
    observacion: Optional[str] = None,
    ip_origen: Optional[str] = None,
) -> ReversaCardex:
    """
    Aprueba o rechaza una reversa de Cardex (exclusivo de Administrador General — RN-03).
    Si se aprueba, genera el movimiento compensatorio y actualiza stock/PMP/obra en ACID.
    """
    if getattr(getattr(admin_usuario, "rol", None), "nombre_rol", None) != ROL_ADMIN_GENERAL:
        raise PermissionDenied("RN-03: Solo el Administrador General puede autorizar o rechazar reversas.")

    try:
        reversa = ReversaCardex.objects.select_for_update(of=("self",)).select_related(
            "movimiento_original", "movimiento_original__articulo"
        ).get(pk=id_reversa)
    except ReversaCardex.DoesNotExist as error:
        raise NotFound("La solicitud de reversa no existe.") from error

    if reversa.estado_reversa != "PENDIENTE":
        raise serializers.ValidationError(
            {"estado_reversa": f"La solicitud ya fue resuelta con estado {reversa.estado_reversa}."}
        )

    obs_limpia = (observacion or "").strip()
    ahora = timezone.now()

    if not aprobar:
        reversa.estado_reversa = "RECHAZADA"
        reversa.admin_autorizador = admin_usuario
        reversa.fecha_resolucion = ahora
        reversa.save(update_fields=["estado_reversa", "admin_autorizador", "fecha_resolucion"])

        registrar_bitacora_inmutable(
            usuario=admin_usuario,
            entidad_afectada="reversas_cardex",
            id_registro_afectado=reversa.pk,
            accion="RECHAZAR_REVERSA",
            valor_anterior={"estado_reversa": "PENDIENTE"},
            valor_nuevo={"estado_reversa": "RECHAZADA", "id_movimiento_orig": reversa.movimiento_original_id},
            motivo=obs_limpia or reversa.motivo_obligatorio,
            ip_origen=ip_origen,
        )
        return reversa

    mov_orig = MovimientoCardex.objects.select_for_update().get(pk=reversa.movimiento_original_id)
    _validar_ingreso_sin_nota_credito(mov_orig)
    articulo = Articulo.objects.select_for_update().get(pk=mov_orig.articulo_id)

    if ReversaCardex.objects.filter(
        movimiento_original=mov_orig, estado_reversa="APROBADA"
    ).exclude(pk=reversa.pk).exists():
        raise serializers.ValidationError("El movimiento original ya cuenta con otra reversa aprobada.")

    cantidad_comp = (-mov_orig.cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    stock_anterior = articulo.stock_fisico
    nuevo_stock = (stock_anterior + cantidad_comp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if nuevo_stock < Decimal("0.00"):
        raise serializers.ValidationError(
            f"RN-17: No es posible revertir porque el stock de {articulo.codigo_sku} quedaría negativo."
        )
    if cantidad_comp < Decimal("0.00") and articulo.stock_disponible < abs(cantidad_comp):
        raise serializers.ValidationError(
            f"RN-17: Stock disponible insuficiente ({articulo.stock_disponible}) para revertir el ingreso."
        )

    pmp_anterior = articulo.costo_promedio_pmp
    nuevo_pmp = pmp_anterior
    if cantidad_comp > Decimal("0.00") and nuevo_stock > Decimal("0.00"):
        valor_actual = stock_anterior * pmp_anterior
        valor_devuelto = cantidad_comp * mov_orig.costo_pmp_momento
        nuevo_pmp = ((valor_actual + valor_devuelto) / nuevo_stock).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    articulo.stock_fisico = nuevo_stock
    articulo.costo_promedio_pmp = nuevo_pmp
    articulo.save(update_fields=["stock_fisico", "costo_promedio_pmp"])

    obra_actualizada = None
    if mov_orig.obra_id and mov_orig.tipo_movimiento == "EGRESO_OBRA":
        obra = Obra.objects.select_for_update().get(pk=mov_orig.obra_id)
        egreso = EgresoObra.objects.filter(movimiento=mov_orig).first()
        descuento_obra = (
            egreso.costo_imputado_pmp
            if egreso is not None
            else (abs(mov_orig.cantidad) * mov_orig.costo_pmp_momento).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )
        obra.costo_acumulado_real = max(
            Decimal("0.00"), (obra.costo_acumulado_real - descuento_obra).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        obra.save(update_fields=["costo_acumulado_real"])
        obra_actualizada = obra.codigo_obra

    mov_comp = MovimientoCardex.objects.create(
        articulo=articulo,
        usuario=admin_usuario,
        id_documento_compra=mov_orig.id_documento_compra,
        obra_id=mov_orig.obra_id,
        tipo_movimiento="REVERSA",
        cantidad=cantidad_comp,
        saldo_stock_resultante=nuevo_stock,
        costo_pmp_momento=nuevo_pmp,
        precio_lista_momento=mov_orig.precio_lista_momento,
        observaciones=(
            f"Reversa #{reversa.pk} de movimiento #{mov_orig.pk}: "
            f"{obs_limpia or reversa.motivo_obligatorio}"
        ),
    )

    reversa.movimiento_compensatorio = mov_comp
    reversa.admin_autorizador = admin_usuario
    reversa.estado_reversa = "APROBADA"
    reversa.fecha_resolucion = ahora
    reversa.save(
        update_fields=[
            "movimiento_compensatorio",
            "admin_autorizador",
            "estado_reversa",
            "fecha_resolucion",
        ]
    )

    registrar_bitacora_inmutable(
        usuario=admin_usuario,
        entidad_afectada="movimientos_cardex",
        id_registro_afectado=mov_comp.pk,
        accion="REVERSA_AUTORIZADA",
        valor_anterior={
            "id_movimiento_orig": mov_orig.pk,
            "stock_fisico": str(stock_anterior),
            "costo_promedio_pmp": str(pmp_anterior),
        },
        valor_nuevo={
            "id_reversa": reversa.pk,
            "id_movimiento_comp": mov_comp.pk,
            "stock_fisico": str(nuevo_stock),
            "costo_promedio_pmp": str(nuevo_pmp),
            "obra": obra_actualizada,
        },
        motivo=obs_limpia or reversa.motivo_obligatorio,
        ip_origen=ip_origen,
    )
    return reversa


@transaction.atomic
def registrar_movimiento_bodega_especial(
    *,
    usuario,
    id_articulo: int,
    tipo_movimiento: str,
    cantidad: Decimal,
    motivo: str,
    destino_uso_interno: Optional[str] = None,
    id_obra: Optional[int] = None,
    ip_origen: Optional[str] = None,
) -> MovimientoCardex:
    """
    Registra movimientos operativos de bodega distintos al despacho directo:
    `MERMA`, `DEVOLUCION_PROVEEDOR`, `USO_INTERNO` (salidas) y `AJUSTE_INVENTARIO` (con signo).
    """
    if tipo_movimiento not in TIPOS_MOVIMIENTO_ESPECIAL:
        raise serializers.ValidationError({"tipo_movimiento": "Tipo de movimiento especial no permitido."})

    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise serializers.ValidationError({"motivo": "Debe registrar un motivo para este movimiento."})

    destino_limpio = (destino_uso_interno or "").strip() or None
    if tipo_movimiento == "USO_INTERNO" and not destino_limpio:
        raise serializers.ValidationError(
            {"destino_uso_interno": "Debe indicar el destino o responsable para movimientos de USO_INTERNO."}
        )

    try:
        cantidad = Decimal(str(cantidad)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as error:
        raise serializers.ValidationError({"cantidad": "La cantidad debe ser un número válido."}) from error

    if not cantidad.is_finite() or cantidad == Decimal("0.00"):
        raise serializers.ValidationError({"cantidad": "La cantidad debe ser distinta de cero."})

    if tipo_movimiento != "AJUSTE_INVENTARIO" and cantidad < Decimal("0.00"):
        raise serializers.ValidationError(
            {"cantidad": f"Para {tipo_movimiento}, ingrese la cantidad positiva a rebajar."}
        )

    try:
        articulo = Articulo.objects.select_for_update().get(pk=id_articulo, activo=True)
    except Articulo.DoesNotExist as error:
        raise NotFound("Artículo inexistente o inactivo.") from error

    obra = None
    if id_obra is not None:
        try:
            obra = Obra.objects.get(pk=id_obra)
        except Obra.DoesNotExist as error:
            raise NotFound("La obra referenciada no existe.") from error

    delta = cantidad if tipo_movimiento == "AJUSTE_INVENTARIO" else -cantidad
    stock_anterior = articulo.stock_fisico
    nuevo_stock = (stock_anterior + delta).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if nuevo_stock < Decimal("0.00"):
        raise serializers.ValidationError(
            f"RN-17: Stock insuficiente para {articulo.codigo_sku}. Actual: {stock_anterior}."
        )
    if delta < Decimal("0.00") and articulo.stock_disponible < abs(delta):
        raise serializers.ValidationError(
            f"RN-17: Stock disponible insuficiente ({articulo.stock_disponible}) para {articulo.codigo_sku}."
        )

    articulo.stock_fisico = nuevo_stock
    articulo.save(update_fields=["stock_fisico"])

    movimiento = MovimientoCardex.objects.create(
        articulo=articulo,
        usuario=usuario,
        obra=obra,
        tipo_movimiento=tipo_movimiento,
        cantidad=delta,
        saldo_stock_resultante=nuevo_stock,
        costo_pmp_momento=articulo.costo_promedio_pmp,
        precio_lista_momento=articulo.precio_lista,
        destino_uso_interno=destino_limpio,
        observaciones=motivo_limpio,
    )

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="movimientos_cardex",
        id_registro_afectado=movimiento.pk,
        accion=tipo_movimiento,
        valor_anterior={"stock_fisico": str(stock_anterior)},
        valor_nuevo={
            "stock_fisico": str(nuevo_stock),
            "cantidad": str(delta),
            "sku": articulo.codigo_sku,
        },
        motivo=motivo_limpio,
        ip_origen=ip_origen,
    )
    return movimiento
