from django.db import transaction
from rest_framework import generics

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
)

from .inventario import ArticuloInventarioSerializer, CategoriaInventarioSerializer
from .models import Articulo, Categoria


ROLES_CATALOGO = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_FINANZAS, ROL_SUPERVISOR)


class ArticuloInventarioView(generics.ListCreateAPIView):
    queryset = Articulo.objects.filter(activo=True).select_related("categoria").order_by("codigo_sku")
    serializer_class = ArticuloInventarioSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_CATALOGO
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA)
        return super().get_permissions()

    @transaction.atomic
    def perform_create(self, serializer):
        articulo = serializer.save()
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada="articulos",
            id_registro_afectado=articulo.pk,
            accion="CREAR_ARTICULO",
            motivo="Alta de artículo en catálogo",
            valor_nuevo={"sku": articulo.codigo_sku, "nombre": articulo.nombre},
        )


class CategoriaInventarioView(generics.ListAPIView):
    queryset = Categoria.objects.filter(activo=True).order_by("nombre")
    serializer_class = CategoriaInventarioSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_CATALOGO
    pagination_class = None
