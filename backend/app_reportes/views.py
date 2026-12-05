from datetime import timedelta

from django.db.models import F, Q, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
)
from app_cardex.models import MovimientoCardex
from app_cardex.serializers import MovimientoInventarioSerializer
from app_maestros.models import Articulo
from app_obras.models import Obra

from .models import PagoRegistrado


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
            "lowStockCount": Articulo.objects.filter(
                activo=True, stock_fisico__lte=F("stock_minimo_critico")
            ).count(),
            "recentMovements": MovimientoInventarioSerializer(movimientos, many=True).data,
            "workProgress": [
                {"name": nombre, "status": estado, "progress": None}
                for nombre, estado in obras.values_list("nombre_proyecto", "estado_actual")
            ],
        })
