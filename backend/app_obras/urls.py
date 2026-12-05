from django.urls import path

from .views import ObraDesktopView, OpcionesObraView


urlpatterns = [
    path("", ObraDesktopView.as_view(), name="obras-lista"),
    path("options/", OpcionesObraView.as_view(), name="obras-opciones"),
]
