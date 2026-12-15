from django.urls import path

from .notas_credito_views import (
    BorradorNotaDetalleView,
    ConfirmacionNotaCreditoView,
    LineasDevolviblesView,
    NotaCreditoView,
)
from .views import (
    BorradorCompraDetalleView,
    ConfirmacionCompraView,
    DocumentoCompraView,
    HistorialPreciosArticuloView,
    ProveedoresCompraView,
)


urlpatterns = [
    path("proveedores/", ProveedoresCompraView.as_view(), name="compras-proveedores"),
    path("documentos/", DocumentoCompraView.as_view(), name="compras-documentos"),
    path("documentos/<int:id_documento>/", BorradorCompraDetalleView.as_view(), name="compras-borrador"),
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
    path("notas-credito/", NotaCreditoView.as_view(), name="compras-notas-credito"),
    path("notas-credito/<int:id_nota>/", BorradorNotaDetalleView.as_view(), name="compras-borrador-nota"),
    path(
        "notas-credito/facturas/<int:id_factura>/lineas/",
        LineasDevolviblesView.as_view(),
        name="compras-lineas-devolvibles",
    ),
    path(
        "notas-credito/<int:id_nota>/confirmar/",
        ConfirmacionNotaCreditoView.as_view(),
        name="compras-confirmar-nota-credito",
    ),
]
