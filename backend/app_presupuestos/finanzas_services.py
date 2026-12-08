"""
Servicios transaccionales de Cuentas por Cobrar / Pagar y abonos (CU-10).

- CxC: `pagos` con tipo_flujo='COBRO_CLIENTE' ligados a una obra. Solo se puede
  cobrar una obra FINALIZADA que tenga un presupuesto APROBADO del mismo
  cliente. El monto a cobrar es `obras.presupuesto_asignado`; si está en cero se
  usa el `monto_estimado_neto` de ese presupuesto aprobado.
- CxP: `pagos` con tipo_flujo='PAGO_PROVEEDOR' ligados a un documento de compra
  pagable. La regla de pagabilidad es única (`_filtro_documento_pagable`) y la
  comparten el listado y el registro: documento CONFIRMADO con saldo y tipo
  FACTURA/BOLETA, o una GUÍA de despacho aún no consolidada en una factura.
  Cada abono recalcula `documentos_compra.estado_pago` (PENDIENTE/PARCIAL/PAGADO).
- Los abonos aceptan una `idempotency_key` opcional para no duplicarse ante
  reintentos del cliente.
Toda operación deja rastro forense en `bitacora_auditoria` (RN-06).
"""

from decimal import Decimal
from typing import Optional

from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound

from app_auditoria.services import registrar_bitacora_inmutable
from app_obras.models import Obra

from .models import Pago


DINERO_CERO = Decimal("0.00")


def calcular_estado_pago(monto_total: Decimal, total_pagado: Decimal) -> str:
    """Deriva el estado de pago de un documento de compra a partir de sus abonos."""
    if total_pagado <= DINERO_CERO:
        return "PENDIENTE"
    if total_pagado >= monto_total:
        return "PAGADO"
    return "PARCIAL"


def validar_monto_abono(monto: Decimal, saldo: Decimal) -> None:
    """Rechaza abonos no positivos o que excedan el saldo pendiente."""
    if monto is None or monto <= DINERO_CERO:
        raise serializers.ValidationError(
            {"monto_pagado": "El monto del abono debe ser mayor a cero."}
        )
    if monto > saldo:
        raise serializers.ValidationError(
            {"monto_pagado": f"El monto excede el saldo pendiente ({saldo})."}
        )


# --- Regla única de pagabilidad de documentos de compra (CxP) --------------


def _filtro_documento_pagable(alias: str = "d") -> str:
    """Predicado SQL único de "documento de compra pagable" para CxP.

    Lo comparten el listado y el registro de abonos para que ambos coincidan.
    Un documento es pagable cuando está CONFIRMADO, mantiene saldo
    (PENDIENTE/PARCIAL) y es una FACTURA o BOLETA; una GUÍA de despacho solo es
    pagable mientras no exista una factura/boleta confirmada que la referencie
    (`id_documento_referencia`). Así no se cuenta dos veces la misma deuda.
    """

    return f"""
        {alias}.estado_documento = 'CONFIRMADO'
        AND {alias}.estado_pago IN ('PENDIENTE', 'PARCIAL')
        AND (
            {alias}.tipo_doc IN ('FACTURA', 'BOLETA')
            OR (
                {alias}.tipo_doc = 'GUIA_DESPACHO'
                AND NOT EXISTS (
                    SELECT 1 FROM documentos_compra f
                    WHERE f.id_documento_referencia = {alias}.id_documento_compra
                      AND f.tipo_doc IN ('FACTURA', 'BOLETA')
                      AND f.estado_documento = 'CONFIRMADO'
                )
            )
        )
    """


# --- Idempotencia de abonos ------------------------------------------------


def _obtener_pago_idempotente(
    key: Optional[str],
    *,
    id_documento_compra: Optional[int],
    id_obra: Optional[int],
    monto: Decimal,
) -> Optional[Pago]:
    """Devuelve el abono ya registrado con esa clave (reintento idempotente).

    Si la clave existe con otros datos, es un error del cliente (no un reintento)
    y se rechaza para no devolver silenciosamente un pago ajeno.
    """
    if not key:
        return None
    existente = Pago.objects.filter(idempotency_key=key).first()
    if existente is None:
        return None
    coincide = (
        existente.id_documento_compra == id_documento_compra
        and existente.obra_id == id_obra
        and existente.monto_pagado == monto
    )
    if not coincide:
        raise serializers.ValidationError(
            {"idempotency_key": "La clave de idempotencia ya fue usada con otros datos."}
        )
    return existente


def _crear_pago(**datos) -> tuple[Pago, bool]:
    """Crea el abono; si la clave de idempotencia choca por concurrencia, la reusa.

    Devuelve `(pago, creado)`. `creado=False` indica que fue un reintento y no se
    debe volver a actualizar estado ni bitácora.
    """
    try:
        with transaction.atomic():
            return Pago.objects.create(**datos), True
    except IntegrityError:
        key = datos.get("idempotency_key")
        if key:
            existente = Pago.objects.filter(idempotency_key=key).first()
            if existente is not None:
                return existente, False
        raise


# --- Cuentas por pagar a proveedores --------------------------------------


def _obtener_documento_compra(id_documento_compra: int) -> Optional[dict]:
    """Lee la cabecera mínima del documento de compra (tabla sin modelo ORM).

    En PostgreSQL se bloquea la fila (`FOR UPDATE`) para serializar abonos
    concurrentes; en otros motores (tests SQLite) se omite. La pagabilidad se
    evalúa aparte con `_documento_es_pagable`, reutilizando la misma regla SQL
    que el listado de CxP.
    """
    bloqueo = "FOR UPDATE" if connection.vendor == "postgresql" else ""
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT id_documento_compra, monto_total, estado_pago, estado_documento
            FROM documentos_compra
            WHERE id_documento_compra = %s
            {bloqueo}
            """,
            (id_documento_compra,),
        )
        columnas = [columna[0] for columna in cursor.description]
        fila = cursor.fetchone()
    return dict(zip(columnas, fila)) if fila else None


def _documento_es_pagable(id_documento_compra: int) -> bool:
    """Indica si el documento cumple la regla única de pagabilidad (CxP)."""
    filtro_pagable = _filtro_documento_pagable("d")
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT EXISTS (
                SELECT 1 FROM documentos_compra AS d
                WHERE d.id_documento_compra = %s
                  AND {filtro_pagable}
            )
            """,
            (id_documento_compra,),
        )
        return bool(cursor.fetchone()[0])


def _total_pagado_proveedor(id_documento_compra: int) -> Decimal:
    total = Pago.objects.filter(
        id_documento_compra=id_documento_compra, tipo_flujo="PAGO_PROVEEDOR"
    ).aggregate(total=Sum("monto_pagado"))["total"]
    return total or DINERO_CERO


def _actualizar_estado_pago_documento(id_documento_compra: int, estado_pago: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE documentos_compra SET estado_pago = %s WHERE id_documento_compra = %s",
            (estado_pago, id_documento_compra),
        )


def _consultar_documentos_por_pagar() -> list[dict]:
    """Documentos de compra pagables con saldo pendiente y su total abonado."""
    filtro_pagable = _filtro_documento_pagable("d")
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT d.id_documento_compra, d.tipo_doc, d.folio_documento,
                   p.razon_social AS proveedor, d.fecha_emision, d.fecha_vencimiento,
                   d.monto_total, d.estado_pago,
                   COALESCE(SUM(pg.monto_pagado), 0) AS total_pagado
            FROM documentos_compra AS d
            JOIN proveedores AS p USING (id_proveedor)
            LEFT JOIN pagos AS pg
                   ON pg.id_documento_compra = d.id_documento_compra
                  AND pg.tipo_flujo = 'PAGO_PROVEEDOR'
            WHERE {filtro_pagable}
            GROUP BY d.id_documento_compra, d.tipo_doc, d.folio_documento, p.razon_social,
                     d.fecha_emision, d.fecha_vencimiento, d.monto_total, d.estado_pago
            ORDER BY d.fecha_vencimiento NULLS LAST, d.id_documento_compra
            """
        )
        columnas = [columna[0] for columna in cursor.description]
        return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def listar_cuentas_por_pagar() -> list[dict]:
    """Lista CxP con saldo pendiente calculado."""
    filas = _consultar_documentos_por_pagar()
    for fila in filas:
        monto_total = Decimal(fila["monto_total"])
        total_pagado = Decimal(fila["total_pagado"])
        fila["total_pagado"] = total_pagado
        fila["monto_total"] = monto_total
        fila["saldo_pendiente"] = monto_total - total_pagado
    return filas


@transaction.atomic
def registrar_pago_proveedor(
    *,
    usuario,
    id_documento_compra: int,
    monto_pagado: Decimal,
    medio_pago: str,
    fecha_pago: Optional[object] = None,
    comprobante_ref: Optional[str] = None,
    observaciones: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    ip_origen: Optional[str] = None,
) -> Pago:
    replay = _obtener_pago_idempotente(
        idempotency_key,
        id_documento_compra=id_documento_compra,
        id_obra=None,
        monto=monto_pagado,
    )
    if replay is not None:
        return replay

    documento = _obtener_documento_compra(id_documento_compra)
    if documento is None:
        raise NotFound("El documento de compra no existe.")
    if not _documento_es_pagable(id_documento_compra):
        raise serializers.ValidationError(
            {
                "id_documento_compra": (
                    "El documento no es pagable: debe ser una factura o boleta "
                    "CONFIRMADA con saldo, o una guía de despacho aún no facturada."
                )
            }
        )

    monto_total = Decimal(documento["monto_total"])
    total_previo = _total_pagado_proveedor(id_documento_compra)
    saldo = monto_total - total_previo
    validar_monto_abono(monto_pagado, saldo)

    pago, creado = _crear_pago(
        id_documento_compra=id_documento_compra,
        obra=None,
        usuario_registro=usuario,
        tipo_flujo="PAGO_PROVEEDOR",
        monto_pagado=monto_pagado,
        fecha_pago=fecha_pago or timezone.localdate(),
        medio_pago=medio_pago,
        comprobante_ref=comprobante_ref or "",
        observaciones=observaciones or "",
        idempotency_key=idempotency_key or None,
    )
    if not creado:
        return pago

    nuevo_estado = calcular_estado_pago(monto_total, total_previo + monto_pagado)
    _actualizar_estado_pago_documento(id_documento_compra, nuevo_estado)

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="pagos",
        id_registro_afectado=pago.pk,
        accion="REGISTRAR_PAGO_PROVEEDOR",
        valor_nuevo={
            "id_documento_compra": id_documento_compra,
            "monto_pagado": str(monto_pagado),
            "estado_pago_documento": nuevo_estado,
        },
        motivo="Registro de pago a proveedor",
        ip_origen=ip_origen,
    )
    return pago


# --- Cuentas por cobrar a clientes ----------------------------------------


def _presupuesto_aprobado_obra(obra: Obra):
    """Presupuesto APROBADO del mismo cliente vinculado a la obra, o None."""
    if not obra.id_presupuesto:
        return None
    from .models import Presupuesto

    presupuesto = Presupuesto.objects.filter(pk=obra.id_presupuesto).first()
    if presupuesto is None:
        return None
    if presupuesto.estado != "APROBADO":
        return None
    if presupuesto.cliente_id != obra.cliente_id:
        return None
    return presupuesto


def _monto_a_cobrar_obra(obra: Obra, presupuesto=None) -> Decimal:
    monto = obra.presupuesto_asignado or DINERO_CERO
    if monto > DINERO_CERO:
        return monto
    presupuesto = presupuesto or _presupuesto_aprobado_obra(obra)
    if presupuesto is not None:
        return presupuesto.monto_estimado_neto
    return DINERO_CERO


def _total_cobrado_obra(id_obra: int) -> Decimal:
    total = Pago.objects.filter(
        obra_id=id_obra, tipo_flujo="COBRO_CLIENTE"
    ).aggregate(total=Sum("monto_pagado"))["total"]
    return total or DINERO_CERO


def listar_cuentas_por_cobrar() -> list[dict]:
    """Lista CxC de obras facturables: FINALIZADAS con presupuesto APROBADO del cliente."""
    obras = (
        Obra.objects.select_related("cliente")
        .filter(estado_actual="FINALIZADA")
        .order_by("-fecha_creacion", "-id_obra")
    )
    cobrado_por_obra = {
        id_obra: total
        for id_obra, total in Pago.objects.filter(
            tipo_flujo="COBRO_CLIENTE", obra_id__isnull=False
        )
        .values_list("obra_id")
        .annotate(total=Sum("monto_pagado"))
    }

    filas = []
    for obra in obras:
        presupuesto = _presupuesto_aprobado_obra(obra)
        if presupuesto is None:
            continue
        monto_a_cobrar = _monto_a_cobrar_obra(obra, presupuesto)
        total_cobrado = cobrado_por_obra.get(obra.id_obra) or DINERO_CERO
        filas.append(
            {
                "id_obra": obra.id_obra,
                "codigo_obra": obra.codigo_obra,
                "nombre_proyecto": obra.nombre_proyecto,
                "cliente": obra.cliente.razon_social,
                "estado_actual": obra.estado_actual,
                "monto_a_cobrar": monto_a_cobrar,
                "total_cobrado": total_cobrado,
                "saldo_pendiente": monto_a_cobrar - total_cobrado,
            }
        )
    return filas


@transaction.atomic
def registrar_cobro_cliente(
    *,
    usuario,
    id_obra: int,
    monto_pagado: Decimal,
    medio_pago: str,
    fecha_pago: Optional[object] = None,
    comprobante_ref: Optional[str] = None,
    observaciones: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    ip_origen: Optional[str] = None,
) -> Pago:
    replay = _obtener_pago_idempotente(
        idempotency_key,
        id_documento_compra=None,
        id_obra=id_obra,
        monto=monto_pagado,
    )
    if replay is not None:
        return replay

    try:
        obra = Obra.objects.select_for_update(of=("self",)).get(pk=id_obra)
    except Obra.DoesNotExist as error:
        raise NotFound("La obra solicitada no existe.") from error

    if obra.estado_actual != "FINALIZADA":
        raise serializers.ValidationError(
            {"id_obra": "Solo se puede cobrar una obra en estado FINALIZADA."}
        )

    presupuesto = _presupuesto_aprobado_obra(obra)
    if presupuesto is None:
        raise serializers.ValidationError(
            {"id_obra": "La obra no tiene un presupuesto APROBADO del mismo cliente."}
        )

    monto_a_cobrar = _monto_a_cobrar_obra(obra, presupuesto)
    if monto_a_cobrar <= DINERO_CERO:
        raise serializers.ValidationError(
            {"id_obra": "La obra no tiene un monto a cobrar definido."}
        )

    total_previo = _total_cobrado_obra(id_obra)
    saldo = monto_a_cobrar - total_previo
    validar_monto_abono(monto_pagado, saldo)

    pago, creado = _crear_pago(
        id_documento_compra=None,
        obra=obra,
        usuario_registro=usuario,
        tipo_flujo="COBRO_CLIENTE",
        monto_pagado=monto_pagado,
        fecha_pago=fecha_pago or timezone.localdate(),
        medio_pago=medio_pago,
        comprobante_ref=comprobante_ref or "",
        observaciones=observaciones or "",
        idempotency_key=idempotency_key or None,
    )
    if not creado:
        return pago

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="pagos",
        id_registro_afectado=pago.pk,
        accion="REGISTRAR_COBRO_CLIENTE",
        valor_nuevo={
            "id_obra": id_obra,
            "monto_pagado": str(monto_pagado),
            "saldo_restante": str(saldo - monto_pagado),
        },
        motivo="Registro de cobro a cliente",
        ip_origen=ip_origen,
    )
    return pago
