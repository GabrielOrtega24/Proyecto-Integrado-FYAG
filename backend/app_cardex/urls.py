from django.urls import path

from .views import DespachoObraView, MovimientoInventarioView


urlpatterns = [
    path("movements/", MovimientoInventarioView.as_view(), name="inventario-movimientos"),
    path("movements/dispatch/", DespachoObraView.as_view(), name="inventario-despacho"),
]
