from django.urls import path

from .views import (
    CatalogoTecnicoView,
    DiscrepanciasStockView,
    HojaServicioComprobanteView,
    HojaServicioDetalleView,
    HojaServicioListCreateView,
    MisObrasTecnicoView,
    SincronizarOfflineView,
    SubirEvidenciaView,
)


urlpatterns = [
    path("my-works/", MisObrasTecnicoView.as_view(), name="terreno-mis-obras"),
    path("catalog/", CatalogoTecnicoView.as_view(), name="terreno-catalogo"),
    path("sheets/", HojaServicioListCreateView.as_view(), name="terreno-hojas"),
    path("sheets/sync/", SincronizarOfflineView.as_view(), name="terreno-sync-offline"),
    path("sheets/<int:id_hoja>/", HojaServicioDetalleView.as_view(), name="terreno-hoja-detalle"),
    path(
        "sheets/<int:id_hoja>/receipt/",
        HojaServicioComprobanteView.as_view(),
        name="terreno-hoja-comprobante",
    ),
    path("sheets/<int:id_hoja>/evidence/", SubirEvidenciaView.as_view(), name="terreno-subir-evidencia"),
    path("discrepancies/", DiscrepanciasStockView.as_view(), name="terreno-discrepancias"),
]
