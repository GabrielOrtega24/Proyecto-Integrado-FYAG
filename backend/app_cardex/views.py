from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_SUPERVISOR,
)

from .models import MovimientoCardex, ReversaCardex
from .serializers import (
    DespachoObraSerializer,
    MovimientoEspecialSerializer,
    MovimientoInventarioSerializer,
    ResolucionReversaSerializer,
    ReversaCardexSerializer,
    SolicitudReversaSerializer,
)
from .services import (
    ejecutar_despacho_seguro_a_obra,
    registrar_movimiento_bodega_especial,
    resolver_reversa_cardex,
    solicitar_reversa_cardex,
)


class MovimientoInventarioView(generics.ListAPIView):
    serializer_class = MovimientoInventarioSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_CONSULTA)
    pagination_class = None

    def get_queryset(self):
        qs = MovimientoCardex.objects.select_related("articulo", "obra", "usuario").order_by(
            "-fecha_hora", "-id_movimiento"
        )
        articulo_id = self.request.query_params.get("articulo")
        obra_id = self.request.query_params.get("obra")
        tipo = self.request.query_params.get("tipo")
        if articulo_id:
            qs = qs.filter(articulo_id=articulo_id)
        if obra_id:
            qs = qs.filter(obra_id=obra_id)
        if tipo:
            qs = qs.filter(tipo_movimiento=tipo)
        return qs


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


class MovimientoEspecialView(APIView):
    """POST /api/v1/inventory/movements/special/ — Merma, uso interno, devolución o ajuste."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA)

    def post(self, request):
        serializer = MovimientoEspecialSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movimiento = registrar_movimiento_bodega_especial(
            usuario=request.user,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(
            MovimientoInventarioSerializer(movimiento).data,
            status=status.HTTP_201_CREATED,
        )


class ReversaCardexListCreateView(APIView):
    """
    GET /api/v1/inventory/reversals/ — Lista solicitudes de reversa.
    POST /api/v1/inventory/reversals/ — Crea una solicitud de reversa pendiente (RN-02).
    """

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_CONSULTA)

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA)
        else:
            self.roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_CONSULTA)
        return super().get_permissions()

    def get(self, request):
        qs = ReversaCardex.objects.select_related(
            "movimiento_original",
            "movimiento_original__articulo",
            "usuario_solicitante",
            "admin_autorizador",
        ).order_by("-fecha_solicitud", "-id_reversa")
        estado = request.query_params.get("status")
        if estado:
            qs = qs.filter(estado_reversa=estado)
        return Response(ReversaCardexSerializer(qs, many=True).data)

    def post(self, request):
        serializer = SolicitudReversaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reversa = solicitar_reversa_cardex(
            usuario=request.user,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(ReversaCardexSerializer(reversa).data, status=status.HTTP_201_CREATED)


class ResolverReversaCardexView(APIView):
    """POST /api/v1/inventory/reversals/<id_reversa>/resolve/ — Exclusivo Admin General (RN-03)."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL,)

    def post(self, request, id_reversa: int):
        serializer = ResolucionReversaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reversa = resolver_reversa_cardex(
            admin_usuario=request.user,
            id_reversa=id_reversa,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(ReversaCardexSerializer(reversa).data, status=status.HTTP_200_OK)
