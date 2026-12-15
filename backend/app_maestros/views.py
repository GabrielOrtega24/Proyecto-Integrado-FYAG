from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
)

from .inventario import (
    ArticuloInventarioSerializer,
    CategoriaInventarioSerializer,
    ReservaStockComprometidoSerializer,
)
from .models import Articulo, Categoria


ROLES_CATALOGO = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_FINANZAS, ROL_SUPERVISOR)
ROLES_ESCRITURA_CATALOGO = (ROL_ADMIN_GENERAL, ROL_BODEGA)


def campos_modificados(serializer):
    """Nombres de los campos del modelo cuyo valor cambia en la edición.

    `serializer.validated_data` usa el `source` de cada campo, es decir ya viene
    con el nombre real del modelo (`nombre`, `activo`, `categoria`, ...).
    """
    return [
        campo for campo, valor in serializer.validated_data.items()
        if getattr(serializer.instance, campo) != valor
    ]


class CatalogoBaseView:
    """Lectura para los 4 perfiles del catálogo; escritura solo Admin y Bodega."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_CATALOGO
    pagination_class = None

    def get_permissions(self):
        if self.request.method not in permissions.SAFE_METHODS:
            self.roles_permitidos = ROLES_ESCRITURA_CATALOGO
        return super().get_permissions()

    def auditar(self, entidad, accion, *, registro, valor_anterior=None, valor_nuevo):
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada=entidad,
            id_registro_afectado=registro.pk,
            accion=accion,
            motivo="Mantención de catálogo",
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip_origen=self.request.META.get("REMOTE_ADDR"),
        )


class ArticuloInventarioView(CatalogoBaseView, generics.ListCreateAPIView):
    queryset = Articulo.objects.filter(activo=True).select_related("categoria").order_by("codigo_sku")
    serializer_class = ArticuloInventarioSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        articulo = serializer.save()
        self.auditar(
            "articulos",
            "CREAR_ARTICULO",
            registro=articulo,
            valor_nuevo={"sku": articulo.codigo_sku, "nombre": articulo.nombre},
        )


class ArticuloFichaView(CatalogoBaseView, generics.RetrieveUpdateAPIView):
    queryset = Articulo.objects.select_related("categoria").order_by("codigo_sku")
    serializer_class = ArticuloInventarioSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "PATCH":
            return queryset.select_for_update(of=("self",))
        return queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        anterior = serializer.instance
        activo_anterior = anterior.activo
        modificados = campos_modificados(serializer)
        if not modificados:
            return
        articulo = serializer.save()
        self.auditar(
            "articulos",
            "EDITAR_ARTICULO",
            registro=articulo,
            valor_anterior={"activo": activo_anterior},
            valor_nuevo={"activo": articulo.activo, "campos": modificados},
        )


class CategoriaInventarioView(CatalogoBaseView, generics.ListCreateAPIView):
    queryset = Categoria.objects.filter(activo=True).order_by("nombre")
    serializer_class = CategoriaInventarioSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        categoria = serializer.save()
        self.auditar(
            "categorias",
            "CREAR_CATEGORIA",
            registro=categoria,
            valor_nuevo={
                "nombre": categoria.nombre,
                "codigo_prefijo": categoria.codigo_prefijo,
            },
        )


class ArticuloReservaView(generics.GenericAPIView):
    """POST /api/v1/inventory/items/<pk>/reserve/ — reserva manual de stock comprometido.

    La Bodega fija cuántas unidades quedan reservadas para obras o despachos
    futuros. El despacho y el consumo en terreno liberan la reserva al consumir.
    """

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_ESCRITURA_CATALOGO
    serializer_class = ReservaStockComprometidoSerializer

    @transaction.atomic
    def post(self, request, pk):
        serializador = self.get_serializer(data=request.data)
        serializador.is_valid(raise_exception=True)
        articulo = get_object_or_404(
            Articulo.objects.select_for_update().filter(activo=True), pk=pk
        )
        comprometido = serializador.validated_data["stock_comprometido"]
        if comprometido > articulo.stock_fisico:
            raise ValidationError(
                {
                    "stock_comprometido": (
                        "El stock comprometido no puede superar el stock físico "
                        f"({articulo.stock_fisico})."
                    )
                }
            )

        anterior = articulo.stock_comprometido
        articulo.stock_comprometido = comprometido
        articulo.save(update_fields=["stock_comprometido"])
        registrar_bitacora_inmutable(
            usuario=request.user,
            entidad_afectada="articulos",
            id_registro_afectado=articulo.pk,
            accion="ACTUALIZAR_STOCK_COMPROMETIDO",
            motivo=serializador.validated_data["motivo"],
            valor_anterior={"stock_comprometido": f"{anterior:.2f}"},
            valor_nuevo={
                "stock_comprometido": f"{comprometido:.2f}",
                "sku": articulo.codigo_sku,
            },
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(ArticuloInventarioSerializer(articulo).data)


class CategoriaFichaView(CatalogoBaseView, generics.RetrieveUpdateAPIView):
    queryset = Categoria.objects.order_by("nombre")
    serializer_class = CategoriaInventarioSerializer
    http_method_names = ["get", "patch", "head", "options"]

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        anterior = serializer.instance
        activo_anterior = anterior.activo
        modificados = campos_modificados(serializer)
        if not modificados:
            return
        categoria = serializer.save()
        self.auditar(
            "categorias",
            "EDITAR_CATEGORIA",
            registro=categoria,
            valor_anterior={"activo": activo_anterior},
            valor_nuevo={"activo": categoria.activo, "campos": modificados},
        )
