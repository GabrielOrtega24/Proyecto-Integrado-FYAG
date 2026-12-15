"""Rutas de exportación de informes (CU-15)."""

from django.urls import path

from .views import ReporteExportacionView


urlpatterns = [
    path("<str:tipo>/", ReporteExportacionView.as_view(), name="reporte-exportacion"),
]
