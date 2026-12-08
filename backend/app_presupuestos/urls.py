from django.urls import path

from .views import (
    PresupuestoDetalleView,
    PresupuestoEmitirView,
    PresupuestoListaView,
    PresupuestoResolverView,
)


urlpatterns = [
    path("", PresupuestoListaView.as_view(), name="presupuestos-lista"),
    path("<int:id_presupuesto>/", PresupuestoDetalleView.as_view(), name="presupuestos-detalle"),
    path("<int:id_presupuesto>/emit/", PresupuestoEmitirView.as_view(), name="presupuestos-emitir"),
    path("<int:id_presupuesto>/resolve/", PresupuestoResolverView.as_view(), name="presupuestos-resolver"),
]
