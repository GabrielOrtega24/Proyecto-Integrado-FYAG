from django.urls import path

from .inventario_fisico import (
    AprobarAjusteInventarioView,
    CerrarInventarioFisicoView,
    ConteoArticuloView,
    InventarioFisicoDetailView,
    InventarioFisicoListCreateView,
)
from .views import (
    DespachoObraView,
    MovimientoEspecialView,
    MovimientoInventarioView,
    ResolverReversaCardexView,
    ReversaCardexListCreateView,
)


urlpatterns = [
    path("physical-counts/", InventarioFisicoListCreateView.as_view(), name="inventario-fisico-lista"),
    path(
        "physical-counts/<int:pk>/", InventarioFisicoDetailView.as_view(), name="inventario-fisico-detalle",
    ),
    path(
        "physical-counts/<int:pk>/items/<int:id_articulo>/",
        ConteoArticuloView.as_view(),
        name="inventario-fisico-conteo",
    ),
    path(
        "physical-counts/<int:pk>/close/", CerrarInventarioFisicoView.as_view(), name="inventario-fisico-cierre",
    ),
    path(
        "physical-counts/<int:pk>/items/<int:id_articulo>/adjust/",
        AprobarAjusteInventarioView.as_view(),
        name="inventario-fisico-aprobar-ajuste",
    ),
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
