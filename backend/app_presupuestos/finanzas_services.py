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
from app_compras.guias import conciliacion_habilitada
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
    """Bloquea la compra contra pagos, conciliaciones y notas de crédito concurrentes."""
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


def _actualizar_estado_pago_documento(id_documento_compra: int, estado_pago: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE documentos_compra SET estado_pago = %s WHERE id_documento_compra = %s",
            (estado_pago, id_documento_compra),
        )


def _consultar_documentos_por_pagar(id_documento_compra: int | None = None) -> list[dict]:
    """Agrupa los abonos de guías conciliadas y calcula los créditos confirmados."""
    filtro_compra = "" if id_documento_compra is None else "AND d.id_documento_compra = %s"
    parametros = () if id_documento_compra is None else (id_documento_compra,)
    with connection.cursor() as cursor:
        guias_conciliadas = """
            SELECT CAST(NULL AS INTEGER) AS id_factura, CAST(NULL AS INTEGER) AS id_guia WHERE 1 = 0
        """
        if connection.vendor == "postgresql" and conciliacion_habilitada(cursor):
            guias_conciliadas = """
                SELECT id_factura, id_guia FROM facturas_guias_compra
                WHERE conciliada_en IS NOT NULL
            """
        cursor.execute(
            f"""
            WITH guias_conciliadas AS (
                {guias_conciliadas}
            ), guias_facturadas AS (
                SELECT id_factura, id_guia FROM guias_conciliadas
                UNION ALL
                SELECT MIN(f.id_documento_compra), g.id_documento_compra
                FROM documentos_compra f
                JOIN documentos_compra g ON g.id_documento_compra = f.id_documento_referencia
                    AND g.id_proveedor = f.id_proveedor
                WHERE f.tipo_doc IN ('FACTURA', 'BOLETA')
                    AND f.estado_documento = 'CONFIRMADO'
                    AND g.tipo_doc = 'GUIA_DESPACHO'
                    AND NOT EXISTS (
                        SELECT 1 FROM guias_conciliadas k WHERE k.id_guia = g.id_documento_compra
                    )
                GROUP BY g.id_documento_compra
            ), abonos AS (
                SELECT COALESCE(g.id_factura, pg.id_documento_compra) AS id_compra,
                       SUM(pg.monto_pagado) AS total_pagado
                FROM pagos pg
                LEFT JOIN guias_facturadas g ON g.id_guia = pg.id_documento_compra
                WHERE pg.tipo_flujo = 'PAGO_PROVEEDOR'
                GROUP BY COALESCE(g.id_factura, pg.id_documento_compra)
            ), creditos AS (
                SELECT id_documento_referencia AS id_compra, id_proveedor,
                       SUM(monto_total) AS total_notas_credito
                FROM documentos_compra
                WHERE tipo_doc = 'NOTA_CREDITO' AND estado_documento = 'CONFIRMADO'
                GROUP BY id_documento_referencia, id_proveedor
            )
            SELECT d.id_documento_compra, d.tipo_doc, d.folio_documento,
                   p.razon_social AS proveedor, d.fecha_emision, d.fecha_vencimiento,
                   d.monto_total, COALESCE(a.total_pagado, 0) AS total_pagado,
                   COALESCE(c.total_notas_credito, 0) AS total_notas_credito
            FROM documentos_compra d
            JOIN proveedores p USING (id_proveedor)
            LEFT JOIN abonos a ON a.id_compra = d.id_documento_compra
            LEFT JOIN creditos c ON c.id_compra = d.id_documento_compra
                AND c.id_proveedor = d.id_proveedor
            WHERE d.estado_documento = 'CONFIRMADO'
                AND d.estado_pago IN ('PENDIENTE', 'PARCIAL')
                AND d.tipo_doc IN ('FACTURA', 'BOLETA', 'GUIA_DESPACHO')
                AND NOT EXISTS (
                    SELECT 1 FROM guias_facturadas g WHERE g.id_guia = d.id_documento_compra
                )
                {filtro_compra}
            ORDER BY d.fecha_vencimiento NULLS LAST, d.id_documento_compra
            """,
            parametros,
        )
        columnas = [columna[0] for columna in cursor.description]
        return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def _calcular_saldo_proveedor(fila: dict) -> dict:
    for campo in ("monto_total", "total_pagado", "total_notas_credito"):
        fila[campo] = Decimal(str(fila[campo])).quantize(Decimal("0.01"))
    exigible = fila["monto_total"] - fila["total_notas_credito"]
    fila["saldo_pendiente"] = exigible - fila["total_pagado"]
    fila["estado_pago"] = calcular_estado_pago(exigible, fila["total_pagado"])
    return fila


def listar_cuentas_por_pagar() -> list[dict]:
    filas = map(_calcular_saldo_proveedor, _consultar_documentos_por_pagar())
    return [fila for fila in filas if fila["saldo_pendiente"] > DINERO_CERO]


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
    replay = _obtener_pago_idempotente(
        idempotency_key,
        id_documento_compra=id_documento_compra,
        id_obra=None,
        monto=monto_pagado,
    )
    if replay is not None:
        return replay
    cuentas = _consultar_documentos_por_pagar(id_documento_compra)
    if not cuentas:
        raise serializers.ValidationError(
            {"id_documento_compra": "La compra no es pagable o ya fue conciliada con una factura."}
        )

    cuenta = _calcular_saldo_proveedor(cuentas[0])
    validar_monto_abono(monto_pagado, cuenta["saldo_pendiente"])
    monto_total = cuenta["monto_total"] - cuenta["total_notas_credito"]
    total_previo = cuenta["total_pagado"]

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
