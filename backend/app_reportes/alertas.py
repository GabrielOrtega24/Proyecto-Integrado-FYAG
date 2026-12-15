"""CU-14 — Semáforos y motor de alertas del dashboard gerencial.

Semáforo de presupuesto por obra, semáforo de stock por artículo, facturas de
proveedores vencidas/por vencer (con saldo pendiente) y cuentas por cobrar
pendientes con antigüedad. El esquema no registra fecha de vencimiento de cobro,
así que esa alerta se reporta como saldo pendiente + antigüedad, sin calificar
de morosa (decisión acordada con el usuario).
"""

import logging
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.models import Usuario
from app_auth.permissions import ROL_FINANZAS
from app_maestros.models import Articulo
from app_obras.models import Obra
from app_presupuestos.finanzas_services import (
    listar_cuentas_por_cobrar,
    listar_cuentas_por_pagar,
)

logger = logging.getLogger("fyag.alertas")

UMBRAL_AMARILLO_PCT = Decimal("80")
# La regla del semáforo de stock vive en el modelo; se conserva el nombre por compatibilidad.
FACTOR_STOCK_BAJO = Articulo.FACTOR_STOCK_BAJO
DIAS_POR_DEFECTO = 7
DIAS_MAXIMO = 365


class CorreoNoDisponible(APIException):
    """El envío de alertas es una acción explícita: su fallo debe ser visible."""

    status_code = 503
    default_detail = (
        "No se pudieron enviar las alertas por correo. Revisa la configuración SMTP."
    )
    default_code = "correo_no_disponible"


def _decimal(valor) -> Decimal:
    if valor in (None, ""):
        return Decimal("0.00")
    return Decimal(str(valor))


def _fecha(valor):
    """Normaliza fechas: SQL crudo sobre SQLite las devuelve como texto."""
    if valor is None:
        return None
    if isinstance(valor, str):
        return date.fromisoformat(valor[:10])
    return valor


def semaforo_presupuesto() -> dict:
    """Consumo del presupuesto asignado por obra (RN: alerta temprana de sobrecosto)."""
    obras = (
        Obra.objects.exclude(estado_actual="CANCELADA")
        .select_related("cliente")
        .order_by("-costo_acumulado_real", "codigo_obra")
    )
    conteo = {"GREEN": 0, "YELLOW": 0, "RED": 0, "NO_BUDGET": 0}
    items = []
    for obra in obras:
        asignado = _decimal(obra.presupuesto_asignado)
        costo = _decimal(obra.costo_acumulado_real)
        if asignado <= 0:
            estado, usado = "NO_BUDGET", None
        else:
            # Comparar con el valor exacto: redondear antes de clasificar deja
            # sobrecostos por centavos en amarillo y casi-80% en verde.
            excedido = costo > asignado
            proporcion = costo / asignado * 100
            if excedido:
                estado = "RED"
            elif proporcion >= UMBRAL_AMARILLO_PCT:
                estado = "YELLOW"
            else:
                estado = "GREEN"
            usado = proporcion.quantize(Decimal("0.01"))
        conteo[estado] += 1
        items.append(
            {
                "id": obra.pk,
                "code": obra.codigo_obra,
                "name": obra.nombre_proyecto,
                "client": obra.cliente.razon_social,
                "budget": asignado,
                "actualCost": costo,
                "usedPct": usado,
                "status": estado,
            }
        )
    return {
        "green": conteo["GREEN"],
        "yellow": conteo["YELLOW"],
        "red": conteo["RED"],
        "noBudget": conteo["NO_BUDGET"],
        "works": items,
    }


def semaforo_stock() -> dict:
    """Stock disponible frente al mínimo crítico de cada artículo activo.

    La clasificación vive en `Articulo.estado_stock` para que el semáforo y el
    resumen del dashboard no puedan divergir.
    """
    conteo = {"CRITICAL": 0, "LOW": 0, "OK": 0}
    items = []
    for articulo in Articulo.objects.filter(activo=True).order_by("codigo_sku"):
        fisico = _decimal(articulo.stock_fisico)
        minimo = _decimal(articulo.stock_minimo_critico)
        estado = articulo.estado_stock
        conteo[estado] += 1
        if estado != "OK":
            items.append(
                {
                    "sku": articulo.codigo_sku,
                    "name": articulo.nombre,
                    "stock": fisico,
                    "available": _decimal(articulo.stock_disponible),
                    "minimumStock": minimo,
                    "status": estado,
                }
            )
    return {
        "critical": conteo["CRITICAL"],
        "low": conteo["LOW"],
        "ok": conteo["OK"],
        "items": items,
    }


def alertas_cuentas_por_pagar(dias: int = DIAS_POR_DEFECTO) -> dict:
    """Facturas/boletas de proveedor vencidas o por vencer dentro de `dias`."""
    hoy = timezone.localdate()
    vencidas: list[dict] = []
    proximas: list[dict] = []
    sin_fecha = 0

    for fila in listar_cuentas_por_pagar():
        saldo = _decimal(fila.get("saldo_pendiente"))
        if saldo <= 0:
            continue
        vencimiento = _fecha(fila.get("fecha_vencimiento"))
        if vencimiento is None:
            sin_fecha += 1
            continue
        dias_restantes = (vencimiento - hoy).days
        item = {
            "documentId": fila["id_documento_compra"],
            "documentType": fila["tipo_doc"],
            "folio": fila["folio_documento"],
            "supplier": fila["proveedor"],
            "dueDate": vencimiento,
            "daysLeft": dias_restantes,
            "outstanding": saldo,
        }
        if dias_restantes < 0:
            vencidas.append(item)
        elif dias_restantes <= dias:
            proximas.append(item)

    vencidas.sort(key=lambda item: item["daysLeft"])
    proximas.sort(key=lambda item: item["daysLeft"])
    return {
        "overdue": vencidas,
        "dueSoon": proximas,
        "days": dias,
        "withoutDueDate": sin_fecha,
    }


def cuentas_por_cobrar() -> dict:
    """Saldo pendiente por obra con antigüedad desde su creación."""
    hoy = timezone.localdate()
    fechas_creacion = dict(Obra.objects.values_list("id_obra", "fecha_creacion"))
    items = []
    total = Decimal("0.00")

    for fila in listar_cuentas_por_cobrar():
        saldo = _decimal(fila.get("saldo_pendiente"))
        if saldo <= 0:
            continue
        creada = fechas_creacion.get(fila["id_obra"])
        antiguedad = (hoy - creada).days if creada else None
        items.append(
            {
                "workId": fila["id_obra"],
                "workCode": fila["codigo_obra"],
                "project": fila["nombre_proyecto"],
                "client": fila["cliente"],
                "amountToCollect": _decimal(fila["monto_a_cobrar"]),
                "collected": _decimal(fila["total_cobrado"]),
                "outstanding": saldo,
                "ageDays": antiguedad,
            }
        )
        total += saldo

    items.sort(key=lambda item: (item["ageDays"] is None, -(item["ageDays"] or 0)))
    return {"totalOutstanding": total, "items": items}


def construir_alertas(dias: int = DIAS_POR_DEFECTO) -> dict:
    return {
        "generatedAt": timezone.localtime().isoformat(),
        "days": dias,
        "budgetTrafficLight": semaforo_presupuesto(),
        "stockTrafficLight": semaforo_stock(),
        "payablesDue": alertas_cuentas_por_pagar(dias),
        "receivables": cuentas_por_cobrar(),
    }


def destinatarios_finanzas() -> list[str]:
    return list(
        Usuario.objects.filter(rol__nombre_rol=ROL_FINANZAS, rol__activo=True, activo=True)
        .exclude(email__isnull=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )


def _texto_alertas(alertas: dict) -> str:
    presupuesto = alertas["budgetTrafficLight"]
    stock = alertas["stockTrafficLight"]
    por_pagar = alertas["payablesDue"]
    por_cobrar = alertas["receivables"]

    lineas = [
        f"Alertas FYAG — {timezone.localdate().isoformat()}",
        "",
        "Semáforo de presupuesto:",
        f"  {presupuesto['red']} obra(s) sobre presupuesto, "
        f"{presupuesto['yellow']} en zona de alerta, {presupuesto['green']} en verde, "
        f"{presupuesto['noBudget']} sin presupuesto asignado.",
    ]
    for obra in presupuesto["works"]:
        if obra["status"] in ("RED", "YELLOW"):
            usado = f"{obra['usedPct']}%" if obra["usedPct"] is not None else "s/presupuesto"
            lineas.append(f"  - {obra['code']} ({obra['client']}): {usado} consumido [{obra['status']}]")

    lineas += [
        "",
        f"Semáforo de stock: {stock['critical']} artículo(s) crítico(s), {stock['low']} bajo(s).",
    ]
    for articulo in stock["items"]:
        lineas.append(
            f"  - {articulo['sku']} {articulo['name']}: {articulo['stock']} "
            f"(mínimo {articulo['minimumStock']}) [{articulo['status']}]"
        )

    lineas += [
        "",
        f"Facturas de proveedor vencidas: {len(por_pagar['overdue'])}.",
    ]
    for factura in por_pagar["overdue"]:
        lineas.append(
            f"  - {factura['folio']} {factura['supplier']}: saldo {factura['outstanding']} "
            f"vencida hace {abs(factura['daysLeft'])} día(s)."
        )
    lineas.append(
        f"Facturas por vencer en {por_pagar['days']} día(s): {len(por_pagar['dueSoon'])}."
    )
    for factura in por_pagar["dueSoon"]:
        lineas.append(
            f"  - {factura['folio']} {factura['supplier']}: saldo {factura['outstanding']} "
            f"vence en {factura['daysLeft']} día(s)."
        )
    if por_pagar["withoutDueDate"]:
        lineas.append(
            f"Documentos con saldo sin fecha de vencimiento: {por_pagar['withoutDueDate']}."
        )

    lineas += [
        "",
        f"Cuentas por cobrar pendientes: {len(por_cobrar['items'])} "
        f"por un total de {por_cobrar['totalOutstanding']}.",
    ]
    for cobro in por_cobrar["items"]:
        antiguedad = (
            f"{cobro['ageDays']} día(s) de antigüedad"
            if cobro["ageDays"] is not None
            else "sin antigüedad calculable"
        )
        lineas.append(
            f"  - {cobro['workCode']} ({cobro['client']}): saldo {cobro['outstanding']}, {antiguedad}."
        )

    lineas += ["", "Este mensaje se generó automáticamente. Por favor no responder."]
    return "\n".join(lineas)


def enviar_alertas(*, usuario=None, dias: int = DIAS_POR_DEFECTO, ip_origen=None) -> list[str]:
    """Envía el resumen de alertas a Finanzas. Lanza 400 sin destinatarios, 503 si SMTP falla."""
    destinatarios = destinatarios_finanzas()
    if not destinatarios:
        raise ValidationError(
            {
                "detail": (
                    "No hay usuarios activos con perfil Administrativo y Finanzas "
                    "para recibir las alertas."
                )
            }
        )

    alertas = construir_alertas(dias)
    cuerpo = _texto_alertas(alertas)
    mensaje = EmailMessage(
        subject=f"Alertas FYAG — {timezone.localdate().isoformat()}",
        body=cuerpo,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=destinatarios,
    )
    try:
        mensaje.send(fail_silently=False)
    except Exception as error:
        logger.warning("No se pudieron enviar las alertas del dashboard", exc_info=True)
        raise CorreoNoDisponible() from error

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="alertas",
        id_registro_afectado="0",
        accion="ENVIAR_ALERTAS",
        motivo="Despacho manual de alertas" if usuario else "Despacho programado de alertas",
        valor_nuevo={
            "destinatarios": destinatarios,
            "dias": dias,
            "facturas_vencidas": len(alertas["payablesDue"]["overdue"]),
            "facturas_por_vencer": len(alertas["payablesDue"]["dueSoon"]),
            "cuentas_por_cobrar": len(alertas["receivables"]["items"]),
        },
        ip_origen=ip_origen,
    )
    return destinatarios
