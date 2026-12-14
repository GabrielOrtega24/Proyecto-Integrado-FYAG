from django.urls import path

from .views import (
    CatalogoTecnicoView,
    CotizarRequerimientoView,
    DiscrepanciasStockView,
    HojaServicioComprobanteView,
    HojaServicioDetalleView,
    HojaServicioListCreateView,
    MisObrasTecnicoView,
    RechazarRequerimientoView,
    RequerimientosTerrenoView,
    ResolverDiscrepanciaView,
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
    path(
        "discrepancies/<int:id_consumo>/resolve/",
        ResolverDiscrepanciaView.as_view(),
        name="terreno-resolver-discrepancia",
    ),
    path(
        "requirements/",
        RequerimientosTerrenoView.as_view(),
        name="terreno-requerimientos",
    ),
    path(
        "requirements/<int:id_requerimiento>/quote/",
        CotizarRequerimientoView.as_view(),
        name="terreno-cotizar-requerimiento",
    ),
    path(
        "requirements/<int:id_requerimiento>/reject/",
        RechazarRequerimientoView.as_view(),
        name="terreno-rechazar-requerimiento",
    ),
]
