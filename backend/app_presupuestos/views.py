"""Vistas del módulo de Presupuestos (CU-10) bajo RBAC y prohibición de borrado físico."""

from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
)

from .models import Presupuesto
from .serializers import (
    PresupuestoActualizacionSerializer,
    PresupuestoCreacionSerializer,
    PresupuestoSerializer,
    ResolverPresupuestoSerializer,
)
from .services import (
    actualizar_presupuesto_borrador,
    crear_presupuesto,
    emitir_presupuesto,
    resolver_presupuesto,
)


ROLES_LECTURA_PRESUPUESTO = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_SUPERVISOR, ROL_CONSULTA)
ROLES_EMISION_PRESUPUESTO = (ROL_ADMIN_GENERAL, ROL_FINANZAS)
ROLES_RESOLUCION_PRESUPUESTO = (ROL_ADMIN_GENERAL,)


def _obtener_presupuesto(id_presupuesto: int) -> Presupuesto:
    try:
        return Presupuesto.objects.select_related("cliente", "usuario_emisor").get(
            pk=id_presupuesto
        )
    except Presupuesto.DoesNotExist as error:
        raise NotFound("El presupuesto solicitado no existe.") from error


class PresupuestoListaView(generics.ListCreateAPIView):
    """GET /api/v1/presupuestos/ — lista; POST — crea un presupuesto en BORRADOR."""

    serializer_class = PresupuestoSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_PRESUPUESTO
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = ROLES_EMISION_PRESUPUESTO
        else:
            self.roles_permitidos = ROLES_LECTURA_PRESUPUESTO
        return super().get_permissions()

    def get_queryset(self):
        presupuestos = Presupuesto.objects.select_related(
            "cliente", "usuario_emisor"
        ).order_by("-fecha_emision", "-id_presupuesto")

        estado = self.request.query_params.get("status")
        if estado:
            presupuestos = presupuestos.filter(estado=estado)

        cliente_id = self.request.query_params.get("client")
        if cliente_id:
            try:
                cliente_id_int = int(cliente_id)
            except (TypeError, ValueError) as error:
                raise ValidationError(
                    {"client": "El filtro 'client' debe ser un identificador numérico."}
                ) from error
            presupuestos = presupuestos.filter(cliente_id=cliente_id_int)

        return presupuestos

    def create(self, request, *args, **kwargs):
        serializer = PresupuestoCreacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        presupuesto = crear_presupuesto(
            usuario=request.user,
            datos_validados=serializer.validated_data,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            PresupuestoSerializer(presupuesto).data,
            status=status.HTTP_201_CREATED,
        )


class PresupuestoDetalleView(APIView):
    """GET/PATCH /api/v1/presupuestos/<id>/ — detalle y edición controlada de borrador."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_PRESUPUESTO

    def get_permissions(self):
        if self.request.method == "PATCH":
            self.roles_permitidos = ROLES_EMISION_PRESUPUESTO
        else:
            self.roles_permitidos = ROLES_LECTURA_PRESUPUESTO
        return super().get_permissions()

    def get(self, request, id_presupuesto: int):
        presupuesto = _obtener_presupuesto(id_presupuesto)
        return Response(PresupuestoSerializer(presupuesto).data, status=status.HTTP_200_OK)

    def patch(self, request, id_presupuesto: int):
        serializer = PresupuestoActualizacionSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        presupuesto = actualizar_presupuesto_borrador(
            usuario=request.user,
            id_presupuesto=id_presupuesto,
            datos_validados=serializer.validated_data,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(PresupuestoSerializer(presupuesto).data, status=status.HTTP_200_OK)


class PresupuestoEmitirView(APIView):
    """POST /api/v1/presupuestos/<id>/emit/ — BORRADOR -> PENDIENTE."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_EMISION_PRESUPUESTO

    def post(self, request, id_presupuesto: int):
        presupuesto = emitir_presupuesto(
            usuario=request.user,
            id_presupuesto=id_presupuesto,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(PresupuestoSerializer(presupuesto).data, status=status.HTTP_200_OK)


class PresupuestoResolverView(APIView):
    """POST /api/v1/presupuestos/<id>/resolve/ — PENDIENTE -> APROBADO/RECHAZADO."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_RESOLUCION_PRESUPUESTO

    def post(self, request, id_presupuesto: int):
        serializer = ResolverPresupuestoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        presupuesto = resolver_presupuesto(
            usuario=request.user,
            id_presupuesto=id_presupuesto,
            nuevo_estado=serializer.validated_data["estado"],
            motivo=serializer.validated_data["motivo"],
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(PresupuestoSerializer(presupuesto).data, status=status.HTTP_200_OK)
