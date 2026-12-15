from django.urls import path

from .views import (
    AlertasDashboardView,
    EnviarAlertasDashboardView,
    ResumenOperacionalView,
)


urlpatterns = [
    path("summary/", ResumenOperacionalView.as_view(), name="resumen-operacional"),
    path("alerts/", AlertasDashboardView.as_view(), name="dashboard-alertas"),
    path(
        "alerts/send/",
        EnviarAlertasDashboardView.as_view(),
        name="dashboard-alertas-enviar",
    ),
]
