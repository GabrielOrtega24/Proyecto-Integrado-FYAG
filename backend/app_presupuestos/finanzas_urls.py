"""Rutas de Finanzas / Cobranzas (CU-10), servidas bajo /api/v1/finanzas/."""

from django.urls import path

from .finanzas_views import (
    CuentasPorCobrarView,
    CuentasPorPagarView,
    RegistrarCobroClienteView,
    RegistrarPagoProveedorView,
)


urlpatterns = [
    path("cuentas-por-pagar/", CuentasPorPagarView.as_view(), name="finanzas-cuentas-por-pagar"),
    path(
        "cuentas-por-pagar/<int:id_documento_compra>/pagos/",
        RegistrarPagoProveedorView.as_view(),
        name="finanzas-pago-proveedor",
    ),
    path("cuentas-por-cobrar/", CuentasPorCobrarView.as_view(), name="finanzas-cuentas-por-cobrar"),
    path(
        "cuentas-por-cobrar/<int:id_obra>/pagos/",
        RegistrarCobroClienteView.as_view(),
        name="finanzas-cobro-cliente",
    ),
]
