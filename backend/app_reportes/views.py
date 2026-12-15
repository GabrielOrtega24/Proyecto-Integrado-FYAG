import re
from datetime import timedelta

from django.db.models import Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
)
from app_cardex.models import MovimientoCardex
from app_cardex.serializers import MovimientoInventarioSerializer
from app_maestros.models import Articulo
from app_obras.models import Obra

from .models import PagoRegistrado
from .reportes import (
    CONTENT_TYPES,
    FORMATOS,
    TIPOS_REPORTE,
    FiltrosReporte,
    construir_informe,
    nombre_archivo,
)
from .alertas import DIAS_MAXIMO, DIAS_POR_DEFECTO, construir_alertas, enviar_alertas


class ResumenOperacionalView(APIView):
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def get(self, request):
        inicio_mes = timezone.localdate().replace(day=1)
        fin_mes = (inicio_mes + timedelta(days=32)).replace(day=1)
        caja = PagoRegistrado.objects.filter(
            fecha_pago__gte=inicio_mes, fecha_pago__lt=fin_mes
        ).aggregate(
            ingresos=Sum("monto_pagado", filter=Q(tipo_flujo="COBRO_CLIENTE"), default=0),
            egresos=Sum("monto_pagado", filter=Q(tipo_flujo="PAGO_PROVEEDOR"), default=0),
        )
        movimientos = MovimientoCardex.objects.select_related(
            "articulo", "obra", "usuario"
        ).order_by("-fecha_hora", "-id_movimiento")[:5]
        obras = Obra.objects.order_by("-fecha_creacion", "-id_obra")[:5]
        return Response({
            "activeWorks": Obra.objects.filter(estado_actual="EN_PROCESO").count(),
            "monthlyRevenue": caja["ingresos"],
            "monthlyCosts": caja["egresos"],
            "lowStockCount": sum(
                1
                for articulo in Articulo.objects.filter(activo=True).only(
                    "stock_fisico", "stock_comprometido", "stock_minimo_critico"
                )
                # KPI "Stock crítico": solo CRITICAL, igual que `criticalItems`
                # del dashboard y el filtro `inventario/critico`. El estado LOW
                # lo reporta aparte `stockTrafficLight.low` en /dashboard/alerts/.
                if articulo.estado_stock == "CRITICAL"
            ),
            "recentMovements": MovimientoInventarioSerializer(movimientos, many=True).data,
            "workProgress": [
                {"name": nombre, "status": estado, "progress": None}
                for nombre, estado in obras.values_list("nombre_proyecto", "estado_actual")
            ],
        })


class ReporteExportacionView(APIView):
    """CU-15: exporta los informes en XLSX o PDF."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_CONSULTA)
    http_method_names = ["get", "head", "options"]

    def perform_content_negotiation(self, request, force=False):
        """`?format=` es un parámetro del informe, no el override de DRF.

        DRF interpreta `?format=` como el formato de respuesta y lanza 404 si no
        existe un renderer con ese nombre. Esta vista lee el formato por su
        cuenta, por lo que se ignora la negociación de contenido.
        """
        renderer = JSONRenderer()
        return (renderer, renderer.media_type)

    def get(self, request, tipo):
        if tipo not in TIPOS_REPORTE:
            raise ValidationError(
                {"tipo": f"Tipo de informe no soportado. Use uno de: {', '.join(TIPOS_REPORTE)}."}
            )

        formato = (request.query_params.get("format") or "xlsx").lower()
        if formato not in FORMATOS:
            raise ValidationError(
                {"format": f"Formato no soportado. Use uno de: {', '.join(FORMATOS)}."}
            )

        try:
            filtros = FiltrosReporte.desde_query(request.query_params)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc

        contenido = construir_informe(tipo, formato, filtros)
        respuesta = HttpResponse(contenido, content_type=CONTENT_TYPES[formato])
        respuesta["Content-Disposition"] = (
            f'attachment; filename="{nombre_archivo(tipo, formato)}"'
        )
        return respuesta


def _dias_consulta(request) -> int:
    """Lee y valida el parámetro `dias` (query en GET, cuerpo en POST)."""
    crudo = request.query_params.get("dias")
    if crudo is None and request.method == "POST":
        crudo = request.data.get("dias", DIAS_POR_DEFECTO)
    if crudo is None:
        crudo = DIAS_POR_DEFECTO

    # `int(5.5)` y `int(True)` no fallan: hay que rechazarlos explícitamente
    # para que el parámetro sea siempre un entero exacto.
    if isinstance(crudo, bool):
        raise ValidationError({"dias": "Debe ser un número entero entre 0 y 365."})
    if isinstance(crudo, int):
        dias = crudo
    elif isinstance(crudo, str) and re.fullmatch(r"\s*\d+\s*", crudo):
        dias = int(crudo.strip())
    else:
        raise ValidationError({"dias": "Debe ser un número entero entre 0 y 365."})

    if dias < 0 or dias > DIAS_MAXIMO:
        raise ValidationError({"dias": "Debe ser un número entero entre 0 y 365."})
    return dias


class AlertasDashboardView(APIView):
    """GET /api/v1/dashboard/alerts/ — semáforos y alertas del dashboard (CU-14)."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        return Response(construir_alertas(_dias_consulta(request)))


class EnviarAlertasDashboardView(APIView):
    """POST /api/v1/dashboard/alerts/send/ — despacha el resumen de alertas a Finanzas."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)
    http_method_names = ["post", "head", "options"]

    def post(self, request):
        dias = _dias_consulta(request)
        destinatarios = enviar_alertas(
            usuario=request.user,
            dias=dias,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            {"enviados": destinatarios, "dias": dias}, status=status.HTTP_200_OK
        )
