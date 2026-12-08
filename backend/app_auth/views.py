"""Vistas REST de autenticación Stateless JWT (Login, Refresh, Logout y Perfil)."""

from django.db import transaction
from django.db.models import Q
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from app_auditoria.services import registrar_bitacora_inmutable

from .models import Rol, Usuario
from .permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
)
from .serializers import (
    LoginJWTSerializer,
    RolSerializer,
    UsuarioActualizacionSerializer,
    UsuarioAdminSerializer,
    UsuarioCreacionSerializer,
    UsuarioPerfilSerializer,
)


class LoginJWTView(APIView):
    """POST /api/v1/auth/login/ — Autentica por RUT + contraseña y enruta por rol JWT."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginJWTSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


class LogoutJWTView(APIView):
    """POST /api/v1/auth/logout/ — Revoca el Refresh Token en la lista negra (Blacklist)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"error": "Debe enviar el campo 'refresh' para cerrar sesión."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except Exception:
            return Response(
                {"error": "Token de actualización inválido o ya revocado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"mensaje": "Sesión cerrada correctamente."}, status=status.HTTP_200_OK)


class PerfilActualView(APIView):
    """GET /api/v1/auth/me/ — Retorna datos y permisos del usuario autenticado."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UsuarioPerfilSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class BaseGestionUsuarios:
    """Permisos y auditoría compartidos por la gestión de usuarios (CU-02)."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL,)

    def auditar(self, usuario, accion, *, campos, valor_anterior=None):
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada="usuarios",
            id_registro_afectado=usuario.pk,
            accion=accion,
            motivo="Gestión de usuarios y roles (CU-02)",
            valor_anterior=valor_anterior,
            valor_nuevo={
                "activo": usuario.activo,
                "rol": usuario.rol.nombre_rol,
                "campos": campos,
            },
            ip_origen=self.request.META.get("REMOTE_ADDR"),
        )


class RolListaView(BaseGestionUsuarios, generics.ListAPIView):
    """GET /api/v1/auth/roles/ — Catálogo de roles RBAC (solo Administrador General)."""

    serializer_class = RolSerializer
    pagination_class = None

    def get_queryset(self):
        return Rol.objects.filter(activo=True).order_by("-nivel_acceso", "nombre_rol")


class UsuarioListaView(BaseGestionUsuarios, generics.ListCreateAPIView):
    """GET/POST /api/v1/auth/usuarios/ — Lista y alta de usuarios (CU-02)."""

    queryset = Usuario.objects.select_related("rol").order_by("nombre_completo", "id_usuario")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UsuarioCreacionSerializer
        return UsuarioAdminSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        activo = self.request.query_params.get("activo")
        if activo is not None:
            qs = qs.filter(activo=serializers.BooleanField().run_validation(activo))
        rol = self.request.query_params.get("rol")
        if rol:
            qs = qs.filter(rol__nombre_rol=rol)
        busqueda = self.request.query_params.get("search", "").strip()
        if busqueda:
            qs = qs.filter(
                Q(nombre_completo__icontains=busqueda)
                | Q(email__icontains=busqueda)
                | Q(rut__icontains=busqueda)
            )
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        usuario = serializer.save()
        self.auditar(usuario, "CREAR_USUARIO", campos=list(serializer.validated_data))


class UsuarioFichaView(BaseGestionUsuarios, generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/auth/usuarios/<id>/ — Ficha, edición e inactivación lógica."""

    queryset = Usuario.objects.select_related("rol")
    serializer_class = UsuarioAdminSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return UsuarioActualizacionSerializer
        return UsuarioAdminSerializer

    @transaction.atomic
    def perform_update(self, serializer):
        anterior = serializer.instance
        campos = [campo for campo in serializer.validated_data]
        if not campos:
            return
        valor_anterior = {"activo": anterior.activo, "rol": anterior.rol.nombre_rol}
        usuario = serializer.save()
        self.auditar(usuario, "EDITAR_USUARIO", campos=campos, valor_anterior=valor_anterior)
