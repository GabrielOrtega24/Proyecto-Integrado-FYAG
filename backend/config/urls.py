"""Enrutamiento principal de la API REST — Proyecto [Omega] FYAG."""

from django.contrib import admin
from django.db import connection
from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Endpoint público de verificación para Render Cloud y monitoreo."""
    db_ok = True
    db_engine = connection.vendor
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
    except Exception:
        db_ok = False
    return Response(
        {
            "status": "ok" if db_ok else "degraded",
            "service": "fyag-omega-api",
            "database_connected": db_ok,
            "database_vendor": db_engine,
        }
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health_check, name="health-check"),
    path("api/v1/auth/", include("app_auth.urls")),
    path("api/v1/auditoria/", include("app_auditoria.urls")),
    path("api/v1/compras/", include("app_compras.urls")),
    path("api/v1/presupuestos/", include("app_presupuestos.urls")),
    path("api/v1/finanzas/", include("app_presupuestos.finanzas_urls")),
    path("api/v1/maestros/", include("app_maestros.proveedores")),
    path("api/v1/maestros/", include("app_maestros.clientes")),
    path("api/v1/maestros/", include("app_maestros.contactos")),
    path("api/v1/inventory/", include("app_maestros.urls")),
    path("api/v1/inventory/", include("app_cardex.urls")),
    path("api/v1/works/", include("app_obras.urls")),
    path("api/v1/field/", include("app_terreno.urls")),
    path("api/v1/dashboard/", include("app_reportes.urls")),
    path("api/v1/reportes/", include("app_reportes.reportes_urls")),
]
