from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_SUPERVISOR,
)

from .models import MovimientoCardex
from .serializers import DespachoObraSerializer, MovimientoInventarioSerializer
from .services import ejecutar_despacho_seguro_a_obra


class MovimientoInventarioView(generics.ListAPIView):
    queryset = MovimientoCardex.objects.select_related("articulo", "obra", "usuario").order_by(
        "-fecha_hora", "-id_movimiento"
    )
    serializer_class = MovimientoInventarioSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA)
    pagination_class = None


class DespachoObraView(APIView):
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_SUPERVISOR)

    def post(self, request):
        serializer = DespachoObraSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movimiento = ejecutar_despacho_seguro_a_obra(
            usuario=request.user,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(
            MovimientoInventarioSerializer(movimiento).data,
            status=status.HTTP_201_CREATED,
        )
