from django.urls import path

from .views import (
    ArticuloFichaView,
    ArticuloInventarioView,
    ArticuloReservaView,
    CategoriaFichaView,
    CategoriaInventarioView,
)


urlpatterns = [
    path("items/", ArticuloInventarioView.as_view(), name="inventario-articulos"),
    path("items/<int:pk>/", ArticuloFichaView.as_view(), name="inventario-articulo"),
    path("items/<int:pk>/reserve/", ArticuloReservaView.as_view(), name="inventario-articulo-reserva"),
    path("categories/", CategoriaInventarioView.as_view(), name="inventario-categorias"),
    path("categories/<int:pk>/", CategoriaFichaView.as_view(), name="inventario-categoria"),
]
