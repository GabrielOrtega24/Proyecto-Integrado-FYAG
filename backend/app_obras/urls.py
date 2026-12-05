from django.urls import path

from .views import (
    ObraCambioEstadoView,
    ObraDesktopView,
    ObraDetalleView,
    ObraEgresosView,
    ObraHistorialEstadosView,
    OpcionesObraView,
)


urlpatterns = [
    path("", ObraDesktopView.as_view(), name="obras-lista"),
    path("options/", OpcionesObraView.as_view(), name="obras-opciones"),
    path("<int:id_obra>/", ObraDetalleView.as_view(), name="obras-detalle"),
    path("<int:id_obra>/status/", ObraCambioEstadoView.as_view(), name="obras-cambiar-estado"),
    path("<int:id_obra>/history/", ObraHistorialEstadosView.as_view(), name="obras-historial"),
    path("<int:id_obra>/dispatches/", ObraEgresosView.as_view(), name="obras-egresos"),
]
