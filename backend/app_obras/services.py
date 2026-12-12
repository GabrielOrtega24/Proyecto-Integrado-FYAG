"""
Servicios transaccionales del módulo de Obras (`app_obras`):
- Máquina de estados estricta (RN-07 a RN-10, CU-09).
- Actualización controlada de obras activas con bitácora forense (RN-06).
- Cálculo de semáforo presupuestario y margen real (RN-14, RN-15).
"""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.db import connection, transaction
from django.db.models import Sum
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_SUPERVISOR
from app_cardex.models import EgresoObra, MovimientoCardex

from .models import HistorialEstadoObra, Obra


ESTADOS_CERRADOS = ("FINALIZADA", "CANCELADA")

# Transiciones válidas según Informe 1 (Sección 8) y DDL PostgreSQL 16
TRANSICIONES_PERMITIDAS = {
    "EN_PROCESO": ("FINALIZADA", "SUSPENDIDA", "CANCELADA"),
    "SUSPENDIDA": ("EN_PROCESO", "CANCELADA"),
    "FINALIZADA": ("EN_PROCESO",),
    "CANCELADA": ("EN_PROCESO",),
}


def _obras_con_bloqueo_pesimista():
    """
    Queryset de obras con `SELECT ... FOR UPDATE` limitado a la fila de `obras`.

    `tecnico_responsable` es nullable, por lo que `select_related` genera un
    LEFT OUTER JOIN. En PostgreSQL, un `FOR UPDATE` sin `of` también intenta
    bloquear el lado nullable de ese join y la consulta falla con:
    "FOR UPDATE cannot be applied to the nullable side of an outer join".
    `of=("self",)` restringe el bloqueo exclusivamente a la tabla `obras`.
    """
    return Obra.objects.select_for_update(of=("self",)).select_related(
        "cliente", "tecnico_responsable"
    )


def calcular_semaforo_presupuesto(
    presupuesto_asignado: Decimal, costo_acumulado_real: Decimal
) -> tuple[Optional[Decimal], str]:
    """
    Calcula el porcentaje de consumo presupuestario y su semáforo:
    - VERDE: < 80%
    - AMARILLO: 80% a 100%
    - ROJO: > 100% (Sobregiro)
    """
    if not presupuesto_asignado or presupuesto_asignado <= 0:
        return None, "SIN_PRESUPUESTO"

    porcentaje = ((costo_acumulado_real / presupuesto_asignado) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if porcentaje > Decimal("100.00"):
        return porcentaje, "ROJO"
    if porcentaje >= Decimal("80.00"):
        return porcentaje, "AMARILLO"
    return porcentaje, "VERDE"


def calcular_resumen_financiero_obra(obra: Obra) -> dict:
    """Consolida presupuesto, costo real (PMP), valorización a lista y margen estimado."""
    valor_lista_egresos = (
        EgresoObra.objects.filter(obra=obra).aggregate(total=Sum("valor_imputado_lista"))["total"]
        or Decimal("0.00")
    )
    consumo_pct, semaforo = calcular_semaforo_presupuesto(
        obra.presupuesto_asignado, obra.costo_acumulado_real
    )
    margen_estimado = (obra.presupuesto_asignado - obra.costo_acumulado_real).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return {
        "valor_lista_materiales": valor_lista_egresos,
        "consumo_presupuesto_pct": consumo_pct,
        "semaforo_presupuesto": semaforo,
        "margen_estimado": margen_estimado,
    }


def obra_tiene_hoja_firmada(id_obra: int) -> bool:
    """
    Verifica en BD si la obra cuenta con al menos una Hoja de Servicio
    respaldada por una firma digital (`evidencias.tipo_evidencia = 'FIRMA_PNG'`).
    """
    tablas = set(connection.introspection.table_names())
    if "hojas_servicio" not in tablas or "evidencias" not in tablas:
        return False

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM hojas_servicio AS hs
                JOIN evidencias AS ev ON ev.id_hoja_servicio = hs.id_hoja_servicio
                WHERE hs.id_obra = %s
                  AND ev.tipo_evidencia = 'FIRMA_PNG'
            )
            """,
            (id_obra,),
        )
        fila = cursor.fetchone()
        return bool(fila and fila[0])


def contar_egresos_sin_resolver(id_obra: int) -> int:
    """
    Verifica cumplimiento de RN-09 antes de cancelar una obra:
    Todo material despachado a la obra debe haber sido devuelto mediante reversa
    autorizada o justificado como merma. Retorna la cantidad de artículos con saldo pendiente.
    """
    egresos = list(
        EgresoObra.objects.filter(obra_id=id_obra).values("movimiento_id", "articulo_id", "cantidad_despachada")
    )
    if not egresos:
        return 0

    movimientos_revertidos = set()
    tablas = set(connection.introspection.table_names())
    if "reversas_cardex" in tablas:
        ids_movimientos = [e["movimiento_id"] for e in egresos]
        placeholders = ", ".join(["%s"] * len(ids_movimientos))
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT id_movimiento_orig
                FROM reversas_cardex
                WHERE estado_reversa = 'APROBADA'
                  AND id_movimiento_orig IN ({placeholders})
                """,
                ids_movimientos,
            )
            movimientos_revertidos = {row[0] for row in cursor.fetchall()}

    despachado_por_articulo: dict[int, Decimal] = defaultdict(Decimal)
    for egreso in egresos:
        if egreso["movimiento_id"] not in movimientos_revertidos:
            despachado_por_articulo[egreso["articulo_id"]] += egreso["cantidad_despachada"]

    if not despachado_por_articulo:
        return 0

    compensaciones = MovimientoCardex.objects.filter(
        obra_id=id_obra,
        tipo_movimiento__in=("REVERSA", "MERMA"),
        articulo_id__in=list(despachado_por_articulo.keys()),
    ).values("articulo_id", "cantidad")

    resuelto_por_articulo: dict[int, Decimal] = defaultdict(Decimal)
    for comp in compensaciones:
        resuelto_por_articulo[comp["articulo_id"]] += abs(comp["cantidad"])

    pendientes = 0
    for articulo_id, cant_despachada in despachado_por_articulo.items():
        if cant_despachada - resuelto_por_articulo[articulo_id] > Decimal("0.00"):
            pendientes += 1
    return pendientes


def validar_requisitos_cierre_obra(obra: Obra) -> list[str]:
    """Valida los requisitos obligatorios de RN-07 para pasar a FINALIZADA."""
    faltantes = []
    if obra.tecnico_responsable_id is None:
        faltantes.append("Debe tener un técnico responsable asignado.")
    if obra.horas_hombre_totales <= Decimal("0.00"):
        faltantes.append("Debe registrar horas-hombre mayores a cero.")
    if obra.costo_acumulado_real <= Decimal("0.00"):
        faltantes.append("Debe registrar costos de materiales o ejecución imputados.")
    if not obra_tiene_hoja_firmada(obra.id_obra):
        faltantes.append("Debe contar con al menos una hoja de servicio firmada por el cliente (FIRMA_PNG).")
    return faltantes


@transaction.atomic
def cambiar_estado_obra(
    *,
    usuario,
    id_obra: int,
    nuevo_estado: str,
    motivo: str,
    ip_origen: Optional[str] = None,
) -> Obra:
    """
    Ejecuta una transición validada de estado de obra bajo bloqueo `SELECT ... FOR UPDATE`:
    - RN-07: Bloquea FINALIZADA sin técnico, horas-hombre, costos o firma digital.
    - RN-08: Rechaza toda transición no contemplada en la tabla oficial.
    - RN-09: Exige resolver materiales despachados antes de pasar a CANCELADA.
    - RN-10: Solo Administrador General puede reabrir obras FINALIZADA o CANCELADA.
    """
    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise serializers.ValidationError({"motivo": "Debe registrar un motivo para el cambio de estado."})

    try:
        obra = _obras_con_bloqueo_pesimista().get(pk=id_obra)
    except Obra.DoesNotExist as error:
        raise NotFound("La obra solicitada no existe.") from error

    rol_usuario = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol_usuario == ROL_SUPERVISOR and obra.supervisor_id != usuario.pk:
        raise PermissionDenied("El supervisor solo puede gestionar el estado de sus propias obras.")

    estado_anterior = obra.estado_actual
    if nuevo_estado == estado_anterior:
        raise serializers.ValidationError(
            {"estado": f"RN-08: La obra ya se encuentra en estado {estado_anterior}."}
        )

    permitidos = TRANSICIONES_PERMITIDAS.get(estado_anterior, ())
    if nuevo_estado not in permitidos:
        raise serializers.ValidationError(
            {
                "estado": (
                    f"RN-08: Transición no permitida desde {estado_anterior} hacia {nuevo_estado}."
                )
            }
        )

    # Reapertura de obra cerrada (RN-10): exclusiva del Administrador General
    if estado_anterior in ESTADOS_CERRADOS and nuevo_estado == "EN_PROCESO":
        if rol_usuario != ROL_ADMIN_GENERAL:
            raise PermissionDenied(
                "RN-10: Solo el Administrador General puede reabrir una obra finalizada o cancelada."
            )

    # Validación estricta de cierre (RN-07)
    if nuevo_estado == "FINALIZADA":
        faltantes = validar_requisitos_cierre_obra(obra)
        if faltantes:
            raise serializers.ValidationError(
                {
                    "estado": "RN-07: Faltan requisitos obligatorios para finalizar la obra.",
                    "requisitos_faltantes": faltantes,
                }
            )

    # Validación de resolución de materiales antes de cancelar (RN-09)
    if nuevo_estado == "CANCELADA":
        pendientes = contar_egresos_sin_resolver(obra.id_obra)
        if pendientes > 0:
            raise serializers.ValidationError(
                {
                    "estado": (
                        f"RN-09: Existen {pendientes} artículo(s) despachados a la obra sin reversa "
                        "ni merma justificada. Resuelva los materiales antes de cancelar."
                    )
                }
            )

    obra.estado_actual = nuevo_estado
    obra.save(update_fields=["estado_actual"])

    HistorialEstadoObra.objects.create(
        obra=obra,
        usuario=usuario,
        estado_anterior=estado_anterior,
        estado_nuevo=nuevo_estado,
        justificacion_cambio=motivo_limpio,
    )

    resumen = calcular_resumen_financiero_obra(obra)
    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="obras",
        id_registro_afectado=obra.pk,
        accion="CAMBIO_ESTADO_OBRA",
        valor_anterior={"estado_actual": estado_anterior},
        valor_nuevo={
            "estado_actual": nuevo_estado,
            "codigo_obra": obra.codigo_obra,
            "margen_estimado": str(resumen["margen_estimado"]),
        },
        motivo=motivo_limpio,
        ip_origen=ip_origen,
    )
    return obra


@transaction.atomic
def actualizar_obra_segura(
    *,
    usuario,
    id_obra: int,
    datos_validados: dict,
    ip_origen: Optional[str] = None,
) -> Obra:
    """
    Actualiza campos operativos de una obra abierta (asignación de técnico, ubicación,
    horas-hombre, presupuesto o fechas planificadas). Bloquea modificaciones si la obra
    está cerrada (RN-10).
    """
    try:
        obra = _obras_con_bloqueo_pesimista().get(pk=id_obra)
    except Obra.DoesNotExist as error:
        raise NotFound("La obra solicitada no existe.") from error

    rol_usuario = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol_usuario == ROL_SUPERVISOR and obra.supervisor_id != usuario.pk:
        raise PermissionDenied("El supervisor solo puede editar sus propias obras.")

    if obra.estado_actual in ESTADOS_CERRADOS:
        raise serializers.ValidationError(
            {
                "estado": (
                    f"RN-10: No se puede modificar una obra en estado {obra.estado_actual}. "
                    "Solicite reapertura al Administrador General si corresponde."
                )
            }
        )

    if "presupuesto_asignado" in datos_validados and rol_usuario not in (ROL_ADMIN_GENERAL, ROL_FINANZAS):
        raise PermissionDenied("Solo Administración o Finanzas puede modificar el presupuesto asignado.")

    if "supervisor" in datos_validados and rol_usuario != ROL_ADMIN_GENERAL:
        raise PermissionDenied("Solo el Administrador General puede reasignar al supervisor de obra.")

    inicio = datos_validados.get("fecha_inicio", obra.fecha_inicio)
    termino = datos_validados.get("fecha_estimada_termino", obra.fecha_estimada_termino)
    if inicio and termino and inicio > termino:
        raise serializers.ValidationError(
            {
                "estimatedEndDate": (
                    "La fecha estimada de término no puede ser anterior a la fecha de inicio."
                )
            }
        )

    if not datos_validados:
        return obra

    valor_anterior = {}
    valor_nuevo = {}
    campos_actualizar = []

    for campo, nuevo_valor in datos_validados.items():
        actual = getattr(obra, campo)
        if actual != nuevo_valor:
            valor_anterior[campo] = str(actual.pk if hasattr(actual, "pk") else actual)
            valor_nuevo[campo] = str(nuevo_valor.pk if hasattr(nuevo_valor, "pk") else nuevo_valor)
            setattr(obra, campo, nuevo_valor)
            campos_actualizar.append(campo)

    if campos_actualizar:
        obra.save(update_fields=campos_actualizar)
        registrar_bitacora_inmutable(
            usuario=usuario,
            entidad_afectada="obras",
            id_registro_afectado=obra.pk,
            accion="ACTUALIZAR_OBRA",
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            motivo=f"Actualización de ficha de obra {obra.codigo_obra}",
            ip_origen=ip_origen,
        )
    return obra
