"""Rutas del módulo de autenticación JWT (`app_auth`)."""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import LoginJWTView, LogoutJWTView, PerfilActualView

urlpatterns = [
    path("login/", LoginJWTView.as_view(), name="auth-login"),
    path("refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutJWTView.as_view(), name="auth-logout"),
    path("me/", PerfilActualView.as_view(), name="auth-me"),
]
