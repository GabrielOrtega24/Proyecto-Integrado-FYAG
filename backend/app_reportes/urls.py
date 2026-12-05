from django.urls import path

from .views import ResumenOperacionalView


urlpatterns = [
    path("summary/", ResumenOperacionalView.as_view(), name="resumen-operacional"),
]
