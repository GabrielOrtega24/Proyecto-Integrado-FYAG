"""
Servicios transaccionales del módulo de Presupuestos (CU-10):
- Creación de presupuestos en estado BORRADOR con código autogenerado.
- Emisión (BORRADOR -> PENDIENTE) por Administración/Finanzas.
- Resolución (PENDIENTE -> APROBADO/RECHAZADO) exclusiva del Administrador General.
- Edición controlada de borradores.
Toda transición deja rastro forense en `bitacora_auditoria` (RN-06).
"""

import uuid
from decimal import Decimal
from typing import Optional

from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import ROL_ADMIN_GENERAL

from .models import Presupuesto


ESTADOS_FINALES = ("APROBADO", "RECHAZADO")
ESTADOS_RESOLUCION = ("APROBADO", "RECHAZADO")


def _presupuestos_con_bloqueo_pesimista():
    """Queryset con `SELECT ... FOR UPDATE` limitado a la fila de `presupuestos`.

    `select_related` sobre FKs no nullable genera INNER JOIN, pero se fija
    `of=("self",)` para bloquear exclusivamente la tabla `presupuestos` y evitar
    cualquier ambigüedad con el join, igual que en `app_obras`.
    """
    return Presupuesto.objects.select_for_update(of=("self",)).select_related(
        "cliente", "usuario_emisor"
    )


def _generar_codigo_presupuesto(presupuesto: Presupuesto) -> str:
    """Código legible y único derivado de la PK autoincremental (seguro ante concurrencia)."""
    return f"PRES-{presupuesto.fecha_emision.year}-{presupuesto.id_presupuesto:04d}"


@transaction.atomic
def crear_presupuesto(
    *,
    usuario,
    datos_validados: dict,
    ip_origen: Optional[str] = None,
) -> Presupuesto:
    """Crea un presupuesto en BORRADOR y asigna su código definitivo.

    Se inserta con un código temporal único y, en la misma transacción, se
    reemplaza por `PRES-AAAA-NNNN` derivado de la PK. Esto evita colisiones de
    secuencia bajo escrituras concurrentes sin depender de `MAX(codigo)`.
    """
    presupuesto = Presupuesto.objects.create(
        cliente=datos_validados["cliente"],
        usuario_emisor=usuario,
        codigo_presupuesto=f"TMP-{uuid.uuid4().hex[:16]}",
        monto_estimado_neto=datos_validados["monto_estimado_neto"],
        margen_esperado_pct=datos_validados["margen_esperado_pct"],
        observaciones=datos_validados.get("observaciones") or "",
        estado="BORRADOR",
    )
    presupuesto.codigo_presupuesto = _generar_codigo_presupuesto(presupuesto)
    presupuesto.save(update_fields=["codigo_presupuesto"])

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="presupuestos",
        id_registro_afectado=presupuesto.pk,
        accion="CREAR_PRESUPUESTO",
        valor_nuevo={
            "codigo_presupuesto": presupuesto.codigo_presupuesto,
            "estado": presupuesto.estado,
            "monto_estimado_neto": str(presupuesto.monto_estimado_neto),
            "margen_esperado_pct": str(presupuesto.margen_esperado_pct),
        },
        motivo="Creación de presupuesto",
        ip_origen=ip_origen,
    )
    return presupuesto


@transaction.atomic
def actualizar_presupuesto_borrador(
    *,
    usuario,
    id_presupuesto: int,
    datos_validados: dict,
    ip_origen: Optional[str] = None,
) -> Presupuesto:
    """Actualiza campos de un presupuesto en BORRADOR. Otros estados son inmutables."""
    try:
        presupuesto = _presupuestos_con_bloqueo_pesimista().get(pk=id_presupuesto)
    except Presupuesto.DoesNotExist as error:
        raise NotFound("El presupuesto solicitado no existe.") from error

    if presupuesto.estado != "BORRADOR":
        raise serializers.ValidationError(
            {
                "estado": (
                    f"Solo se puede editar un presupuesto en BORRADOR "
                    f"(estado actual: {presupuesto.estado})."
                )
            }
        )

    valor_anterior: dict = {}
    valor_nuevo: dict = {}
    campos_actualizar: list[str] = []

    for campo, nuevo_valor in datos_validados.items():
        actual = getattr(presupuesto, campo)
        if actual != nuevo_valor:
            valor_anterior[campo] = str(actual.pk if hasattr(actual, "pk") else actual)
            valor_nuevo[campo] = str(nuevo_valor.pk if hasattr(nuevo_valor, "pk") else nuevo_valor)
            setattr(presupuesto, campo, nuevo_valor)
            campos_actualizar.append(campo)

    if campos_actualizar:
        presupuesto.save(update_fields=campos_actualizar)
        registrar_bitacora_inmutable(
            usuario=usuario,
            entidad_afectada="presupuestos",
            id_registro_afectado=presupuesto.pk,
            accion="ACTUALIZAR_PRESUPUESTO",
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            motivo=f"Actualización de presupuesto {presupuesto.codigo_presupuesto}",
            ip_origen=ip_origen,
        )
    return presupuesto


@transaction.atomic
def emitir_presupuesto(
    *,
    usuario,
    id_presupuesto: int,
    ip_origen: Optional[str] = None,
) -> Presupuesto:
    """BORRADOR -> PENDIENTE. El control de rol se refuerza en la vista (RBAC)."""
    try:
        presupuesto = _presupuestos_con_bloqueo_pesimista().get(pk=id_presupuesto)
    except Presupuesto.DoesNotExist as error:
        raise NotFound("El presupuesto solicitado no existe.") from error

    if presupuesto.estado != "BORRADOR":
        raise serializers.ValidationError(
            {
                "estado": (
                    f"Solo un presupuesto en BORRADOR puede emitirse "
                    f"(estado actual: {presupuesto.estado})."
                )
            }
        )

    estado_anterior = presupuesto.estado
    presupuesto.estado = "PENDIENTE"
    presupuesto.save(update_fields=["estado"])

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="presupuestos",
        id_registro_afectado=presupuesto.pk,
        accion="EMITIR_PRESUPUESTO",
        valor_anterior={"estado": estado_anterior},
        valor_nuevo={"estado": presupuesto.estado},
        motivo=f"Emisión de presupuesto {presupuesto.codigo_presupuesto}",
        ip_origen=ip_origen,
    )
    return presupuesto


@transaction.atomic
def resolver_presupuesto(
    *,
    usuario,
    id_presupuesto: int,
    nuevo_estado: str,
    motivo: str,
    ip_origen: Optional[str] = None,
) -> Presupuesto:
    """PENDIENTE -> APROBADO/RECHAZADO. Exclusivo del Administrador General (CU-10)."""
    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise serializers.ValidationError(
            {"motivo": "Debe registrar un motivo para aprobar o rechazar el presupuesto."}
        )

    if nuevo_estado not in ESTADOS_RESOLUCION:
        raise serializers.ValidationError(
            {"estado": "El estado de resolución debe ser APROBADO o RECHAZADO."}
        )

    try:
        presupuesto = _presupuestos_con_bloqueo_pesimista().get(pk=id_presupuesto)
    except Presupuesto.DoesNotExist as error:
        raise NotFound("El presupuesto solicitado no existe.") from error

    rol_usuario = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol_usuario != ROL_ADMIN_GENERAL:
        raise PermissionDenied(
            "Solo el Administrador General puede aprobar o rechazar presupuestos."
        )

    if presupuesto.estado != "PENDIENTE":
        raise serializers.ValidationError(
            {
                "estado": (
                    f"Solo un presupuesto PENDIENTE puede resolverse "
                    f"(estado actual: {presupuesto.estado})."
                )
            }
        )

    estado_anterior = presupuesto.estado
    presupuesto.estado = nuevo_estado
    presupuesto.save(update_fields=["estado"])

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="presupuestos",
        id_registro_afectado=presupuesto.pk,
        accion="RESOLVER_PRESUPUESTO",
        valor_anterior={"estado": estado_anterior},
        valor_nuevo={"estado": presupuesto.estado, "codigo_presupuesto": presupuesto.codigo_presupuesto},
        motivo=motivo_limpio,
        ip_origen=ip_origen,
    )
    return presupuesto
