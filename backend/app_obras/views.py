from django.db import transaction
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_maestros.models import Cliente

from .models import HistorialEstadoObra, Obra
from .serializers import ObraCreacionSerializer, ObraDesktopSerializer, usuarios_activos_por_rol


ROLES_CREACION_OBRA = (ROL_ADMIN_GENERAL, ROL_SUPERVISOR)


class ObraDesktopView(generics.ListCreateAPIView):
    serializer_class = ObraDesktopSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_SUPERVISOR, ROL_BODEGA)
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = ROLES_CREACION_OBRA
        return super().get_permissions()

    def get_queryset(self):
        obras = Obra.objects.select_related("cliente", "tecnico_responsable").order_by("codigo_obra")
        usuario = self.request.user
        if usuario.rol.nombre_rol == ROL_SUPERVISOR:
            return obras.filter(supervisor=usuario)
        if usuario.rol.nombre_rol == ROL_BODEGA:
            return obras.filter(estado_actual="EN_PROCESO")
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
        )
        return Response(self.get_serializer(obra).data, status=status.HTTP_201_CREATED)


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
        })
