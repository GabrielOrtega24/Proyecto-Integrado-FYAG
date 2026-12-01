"""Vistas REST de autenticación Stateless JWT (Login, Refresh, Logout y Perfil)."""

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import LoginJWTSerializer, UsuarioPerfilSerializer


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
