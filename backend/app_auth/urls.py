"""Rutas del módulo de autenticación JWT (`app_auth`)."""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .presentacion import PresentacionView
from .views import (
    LoginJWTView,
    LogoutJWTView,
    PerfilActualView,
    RolListaView,
    UsuarioFichaView,
    UsuarioListaView,
)

urlpatterns = [
    path("login/", LoginJWTView.as_view(), name="auth-login"),
    path("refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutJWTView.as_view(), name="auth-logout"),
    path("presentacion/", PresentacionView.as_view(), name="auth-presentacion"),
    path("me/", PerfilActualView.as_view(), name="auth-me"),
    path("roles/", RolListaView.as_view(), name="auth-roles"),
    path("usuarios/", UsuarioListaView.as_view(), name="auth-usuarios"),
    path("usuarios/<int:pk>/", UsuarioFichaView.as_view(), name="auth-usuario"),
]
