from django.urls import path

from .views import (
    ConfirmacionCompraView,
    DocumentoCompraView,
    HistorialPreciosArticuloView,
    ProveedoresCompraView,
)


urlpatterns = [
    path("proveedores/", ProveedoresCompraView.as_view(), name="compras-proveedores"),
    path("documentos/", DocumentoCompraView.as_view(), name="compras-documentos"),
    path(
        "documentos/<int:id_documento>/confirmar/",
        ConfirmacionCompraView.as_view(),
        name="compras-confirmar-documento",
    ),
    path(
        "articulos/<int:id_articulo>/historial-precios/",
        HistorialPreciosArticuloView.as_view(),
        name="compras-historial-precios-articulo",
    ),
]
