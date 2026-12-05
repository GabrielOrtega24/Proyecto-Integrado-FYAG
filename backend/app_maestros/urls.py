from django.urls import path

from .views import ArticuloInventarioView, CategoriaInventarioView


urlpatterns = [
    path("items/", ArticuloInventarioView.as_view(), name="inventario-articulos"),
    path("categories/", CategoriaInventarioView.as_view(), name="inventario-categorias"),
]
