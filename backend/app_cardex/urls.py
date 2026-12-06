from django.urls import path

from .views import (
    DespachoObraView,
    MovimientoEspecialView,
    MovimientoInventarioView,
    ResolverReversaCardexView,
    ReversaCardexListCreateView,
)


urlpatterns = [
    path("movements/", MovimientoInventarioView.as_view(), name="inventario-movimientos"),
    path("movements/dispatch/", DespachoObraView.as_view(), name="inventario-despacho"),
    path("movements/special/", MovimientoEspecialView.as_view(), name="inventario-movimiento-especial"),
    path("reversals/", ReversaCardexListCreateView.as_view(), name="inventario-reversas"),
    path(
        "reversals/<int:id_reversa>/resolve/",
        ResolverReversaCardexView.as_view(),
        name="inventario-resolver-reversa",
    ),
]
