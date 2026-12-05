from django.db import transaction
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_cardex.models import EgresoObra
from app_maestros.models import Cliente

from .models import HistorialEstadoObra, Obra
from .serializers import (
    CambioEstadoObraSerializer,
    EgresoObraResumenSerializer,
    HistorialEstadoObraSerializer,
    ObraActualizacionSerializer,
    ObraCreacionSerializer,
    ObraDesktopSerializer,
    ObraDetalleSerializer,
    usuarios_activos_por_rol,
)
from .services import actualizar_obra_segura, cambiar_estado_obra


ROLES_LECTURA_OBRA = (
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_BODEGA,
    ROL_CONSULTA,
)
ROLES_CREACION_OBRA = (ROL_ADMIN_GENERAL, ROL_SUPERVISOR)
ROLES_EDICION_OBRA = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_SUPERVISOR)
ROLES_ESTADO_OBRA = (ROL_ADMIN_GENERAL, ROL_SUPERVISOR)


def _obtener_obra_para_lectura(usuario, id_obra: int) -> Obra:
    try:
        obra = Obra.objects.select_related(
            "cliente", "supervisor", "tecnico_responsable"
        ).get(pk=id_obra)
    except Obra.DoesNotExist as error:
        raise NotFound("La obra solicitada no existe.") from error

    rol_usuario = usuario.rol.nombre_rol
    if rol_usuario == ROL_SUPERVISOR and obra.supervisor_id != usuario.pk:
        raise PermissionDenied("El supervisor solo puede consultar sus propias obras.")
    if rol_usuario == ROL_BODEGA and obra.estado_actual != "EN_PROCESO":
        raise PermissionDenied("Bodega solo tiene visibilidad operativa sobre obras en proceso.")
    return obra


class ObraDesktopView(generics.ListCreateAPIView):
    serializer_class = ObraDesktopSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_OBRA
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = ROLES_CREACION_OBRA
        else:
            self.roles_permitidos = ROLES_LECTURA_OBRA
        return super().get_permissions()

    def get_queryset(self):
        obras = Obra.objects.select_related(
            "cliente", "supervisor", "tecnico_responsable"
        ).order_by("codigo_obra")
        usuario = self.request.user
        rol_usuario = usuario.rol.nombre_rol
        if rol_usuario == ROL_SUPERVISOR:
            obras = obras.filter(supervisor=usuario)
        elif rol_usuario == ROL_BODEGA:
            obras = obras.filter(estado_actual="EN_PROCESO")

        estado = self.request.query_params.get("status")
        if estado:
            obras = obras.filter(estado_actual=estado)
        return obras

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = ObraCreacionSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        obra = serializer.save()
        HistorialEstadoObra.objects.create(
            obra=obra,
            usuario=request.user,
            estado_nuevo=obra.estado_actual,
            justificacion_cambio="Apertura de obra",
        )
        registrar_bitacora_inmutable(
            usuario=request.user,
            entidad_afectada="obras",
            id_registro_afectado=obra.pk,
            accion="CREAR_OBRA",
            motivo="Apertura de obra",
            valor_nuevo={"codigo": obra.codigo_obra, "estado": obra.estado_actual},
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(self.get_serializer(obra).data, status=status.HTTP_201_CREATED)


class ObraDetalleView(APIView):
    """GET y PATCH /api/v1/works/<id_obra>/ — Consulta detalle y edición controlada (RN-10)."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_OBRA

    def get_permissions(self):
        if self.request.method == "PATCH":
            self.roles_permitidos = ROLES_EDICION_OBRA
        else:
            self.roles_permitidos = ROLES_LECTURA_OBRA
        return super().get_permissions()

    def get(self, request, id_obra: int):
        obra = _obtener_obra_para_lectura(request.user, id_obra)
        serializer = ObraDetalleSerializer(obra, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, id_obra: int):
        serializer = ObraActualizacionSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obra = actualizar_obra_segura(
            usuario=request.user,
            id_obra=id_obra,
            datos_validados=serializer.validated_data,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            ObraDetalleSerializer(obra, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class ObraCambioEstadoView(APIView):
    """POST /api/v1/works/<id_obra>/status/ — Máquina de estados de obra (RN-07 a RN-10)."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_ESTADO_OBRA

    def post(self, request, id_obra: int):
        serializer = CambioEstadoObraSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obra = cambiar_estado_obra(
            usuario=request.user,
            id_obra=id_obra,
            nuevo_estado=serializer.validated_data["status"],
            motivo=serializer.validated_data["reason"],
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            ObraDetalleSerializer(obra, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class ObraHistorialEstadosView(APIView):
    """GET /api/v1/works/<id_obra>/history/ — Trazabilidad de transiciones de estado."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_OBRA

    def get(self, request, id_obra: int):
        obra = _obtener_obra_para_lectura(request.user, id_obra)
        historial = (
            HistorialEstadoObra.objects.filter(obra=obra)
            .select_related("usuario")
            .order_by("-fecha_transicion", "-id_historial_estado")
        )
        return Response(HistorialEstadoObraSerializer(historial, many=True).data)


class ObraEgresosView(APIView):
    """GET /api/v1/works/<id_obra>/dispatches/ — Materiales despachados e imputados a la obra."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_OBRA

    def get(self, request, id_obra: int):
        obra = _obtener_obra_para_lectura(request.user, id_obra)
        egresos = (
            EgresoObra.objects.filter(obra=obra)
            .select_related("articulo")
            .order_by("-fecha_despacho", "-id_egreso_obra")
        )
        return Response(
            EgresoObraResumenSerializer(egresos, many=True, context={"request": request}).data
        )


class OpcionesObraView(APIView):
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_CREACION_OBRA

    def get(self, request):
        clientes = Cliente.objects.filter(activo=True).order_by("razon_social", "pk")
        supervisores = usuarios_activos_por_rol(ROL_SUPERVISOR)
        if request.user.rol.nombre_rol == ROL_SUPERVISOR:
            supervisores = supervisores.filter(pk=request.user.pk)
        tecnicos = usuarios_activos_por_rol(ROL_TECNICO)
        return Response({
            "clients": [
                {"id": str(pk), "name": nombre}
                for pk, nombre in clientes.values_list("pk", "razon_social")
            ],
            "supervisors": [
                {"id": str(pk), "name": nombre}
                for pk, nombre in supervisores.order_by("nombre_completo", "pk").values_list("pk", "nombre_completo")
            ],
            "technicians": [
                {"id": str(pk), "name": nombre}
                for pk, nombre in tecnicos.order_by("nombre_completo", "pk").values_list("pk", "nombre_completo")
            ],
            "serviceTypes": [{"id": codigo, "name": nombre} for codigo, nombre in Obra.TIPOS_SERVICIO],
            "statuses": [{"id": codigo, "name": nombre} for codigo, nombre in Obra.ESTADOS_OBRA],
        })
