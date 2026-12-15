"""Selector de cuentas de la base de demostración local."""

from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import AccessToken

from .models import Usuario
from .permissions import (
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from .serializers import UsuarioPerfilSerializer


# Cuentas de muestra de database/02_seed_data.sql. No se aceptan cuentas arbitrarias.
CUENTAS_PRESENTACION = {
    ROL_FINANZAS: "12345678-5",
    ROL_BODEGA: "13456789-9",
    ROL_SUPERVISOR: "14567890-0",
    ROL_TECNICO: "15678901-1",
    ROL_CONSULTA: "16789012-1",
}


class PerfilPresentacionSerializer(serializers.Serializer):
    rol = serializers.ChoiceField(choices=tuple(CUENTAS_PRESENTACION))


class PresentacionView(APIView):
    permission_classes = (RBACPorRolPermission,)
    roles_permitidos = (ROL_ADMIN_GENERAL,)

    def initial(self, request, *args, **kwargs):
        if not (settings.DEBUG and settings.FYAG_PRESENTATION_ENABLED):
            raise Http404
        super().initial(request, *args, **kwargs)

    def get(self, request):
        activos = dict(
            Usuario.objects.filter(
                rut__in=CUENTAS_PRESENTACION.values(), activo=True, rol__activo=True,
            ).values_list("rol__nombre_rol", "rut")
        )
        return Response({
            "roles": [rol for rol, rut in CUENTAS_PRESENTACION.items() if activos.get(rol) == rut],
        })

    def post(self, request):
        serializer = PerfilPresentacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rol = serializer.validated_data["rol"]
        try:
            usuario = Usuario.objects.select_related("rol").get(
                rut=CUENTAS_PRESENTACION[rol], rol__nombre_rol=rol, rol__activo=True, activo=True,
            )
        except Usuario.DoesNotExist as error:
            raise NotFound("La cuenta de presentación no está disponible.") from error
        return Response({
            "access": str(AccessToken.for_user(usuario)),
            "usuario": UsuarioPerfilSerializer(usuario).data,
        })
