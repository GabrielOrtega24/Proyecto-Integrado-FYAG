"""API de cuadratura física de bodega (CU-08, RF-04)."""

from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.models import Usuario
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
)
from app_maestros.models import Articulo

from .models import DetalleInventario, InventarioFisico
from .services import registrar_movimiento_bodega_especial


PERMISOS_CUADRATURA = (ProhibirBorradoFisicoPermission, RBACPorRolPermission)
ROLES_LECTURA_CUADRATURA = (ROL_BODEGA, ROL_ADMIN_GENERAL)


class DetalleConteoSerializer(serializers.ModelSerializer):
    id_articulo = serializers.IntegerField(source="articulo_id")
    codigo_sku = serializers.CharField(source="articulo.codigo_sku")
    nombre_articulo = serializers.CharField(source="articulo.nombre")
    id_movimiento_ajuste = serializers.IntegerField(source="movimiento_ajuste_id", read_only=True)

    class Meta:
        model = DetalleInventario
        fields = (
            "id_articulo", "codigo_sku", "nombre_articulo",
            "stock_sistema_esperado", "stock_fisico_contado", "diferencia_merma",
            "ajuste_aplicado", "id_movimiento_ajuste",
        )


class CabeceraInventarioSerializer(serializers.ModelSerializer):
    id_usuario_bodega = serializers.IntegerField(source="usuario_bodega_id", read_only=True)

    class Meta:
        model = InventarioFisico
        fields = (
            "id_inventario", "id_usuario_bodega", "estado",
            "fecha_apertura", "fecha_cierre", "observaciones_auditoria",
        )
        read_only_fields = ("estado", "fecha_apertura", "fecha_cierre")


class InventarioConDetallesSerializer(CabeceraInventarioSerializer):
    detalles = DetalleConteoSerializer(many=True, read_only=True)

    class Meta(CabeceraInventarioSerializer.Meta):
        fields = (*CabeceraInventarioSerializer.Meta.fields, "detalles")


class CantidadContadaSerializer(serializers.Serializer):
    stock_fisico_contado = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00")
    )


class AjusteInventarioSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=300)


def auditar_conteo(request, *, entidad, registro, accion, anterior=None, nuevo):
    registrar_bitacora_inmutable(
        usuario=request.user,
        entidad_afectada=entidad,
        id_registro_afectado=registro,
        accion=accion,
        motivo="Cuadratura física de bodega",
        valor_anterior=anterior,
        valor_nuevo=nuevo,
        ip_origen=request.META.get("REMOTE_ADDR"),
    )


class InventarioFisicoListCreateView(generics.ListCreateAPIView):
    queryset = InventarioFisico.objects.all()
    serializer_class = CabeceraInventarioSerializer
    permission_classes = PERMISOS_CUADRATURA

    def get_permissions(self):
        self.roles_permitidos = (
            ROLES_LECTURA_CUADRATURA if self.request.method in SAFE_METHODS else (ROL_BODEGA,)
        )
        return super().get_permissions()

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        usuario = Usuario.objects.select_for_update().get(pk=request.user.pk)
        abierto = self.get_queryset().filter(
            usuario_bodega=usuario, estado=InventarioFisico.EN_PROCESO,
        ).first()
        if abierto:
            return Response(self.get_serializer(abierto).data)

        inventario = serializer.save(usuario_bodega=usuario)
        auditar_conteo(
            request, entidad="inventarios_fisicos", registro=inventario.pk,
            accion="ABRIR_INVENTARIO", nuevo={"estado": inventario.estado},
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class InventarioFisicoDetailView(generics.RetrieveAPIView):
    serializer_class = InventarioConDetallesSerializer
    permission_classes = PERMISOS_CUADRATURA
    roles_permitidos = ROLES_LECTURA_CUADRATURA
    queryset = InventarioFisico.objects.prefetch_related("detalles__articulo")


class ConteoArticuloView(APIView):
    permission_classes = PERMISOS_CUADRATURA
    roles_permitidos = (ROL_BODEGA,)

    @transaction.atomic
    def put(self, request, pk, id_articulo):
        inventario = get_object_or_404(InventarioFisico.objects.select_for_update(), pk=pk)
        if inventario.estado == InventarioFisico.FINALIZADO:
            return Response(
                {"detail": "El conteo ya está cerrado."},
                status=status.HTTP_409_CONFLICT,
            )

        serializer = CantidadContadaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cantidad = serializer.validated_data["stock_fisico_contado"]
        articulo = get_object_or_404(Articulo, pk=id_articulo)
        detalle, creado = inventario.detalles.get_or_create(
            articulo=articulo,
            defaults={
                "stock_sistema_esperado": articulo.stock_fisico,
                "stock_fisico_contado": cantidad,
                "diferencia_merma": cantidad - articulo.stock_fisico,
            },
        )

        anterior = None
        if not creado:
            if detalle.stock_fisico_contado == cantidad:
                return Response(DetalleConteoSerializer(detalle).data)
            anterior = {"stock_fisico_contado": str(detalle.stock_fisico_contado)}
            detalle.stock_fisico_contado = cantidad
            detalle.diferencia_merma = cantidad - detalle.stock_sistema_esperado
            detalle.save(update_fields=["stock_fisico_contado", "diferencia_merma"])

        auditar_conteo(
            request, entidad="detalles_inventario", registro=detalle.pk,
            accion="REGISTRAR_CONTEO" if creado else "CORREGIR_CONTEO",
            anterior=anterior,
            nuevo={
                "id_inventario": inventario.pk,
                "id_articulo": articulo.pk,
                "stock_sistema_esperado": str(detalle.stock_sistema_esperado),
                "stock_fisico_contado": str(cantidad),
                "diferencia_merma": str(detalle.diferencia_merma),
            },
        )
        return Response(DetalleConteoSerializer(detalle).data)


class CerrarInventarioFisicoView(APIView):
    permission_classes = PERMISOS_CUADRATURA
    roles_permitidos = (ROL_BODEGA,)

    @transaction.atomic
    def post(self, request, pk):
        inventario = get_object_or_404(InventarioFisico.objects.select_for_update(), pk=pk)
        if inventario.estado == InventarioFisico.FINALIZADO:
            return Response(CabeceraInventarioSerializer(inventario).data)
        if not inventario.detalles.exists():
            return Response(
                {"detail": "Registra al menos un artículo antes de cerrar el conteo."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        inventario.estado = InventarioFisico.FINALIZADO
        inventario.fecha_cierre = timezone.now()
        inventario.save(update_fields=["estado", "fecha_cierre"])
        auditar_conteo(
            request, entidad="inventarios_fisicos", registro=inventario.pk,
            accion="CERRAR_INVENTARIO", anterior={"estado": InventarioFisico.EN_PROCESO},
            nuevo={"estado": inventario.estado, "fecha_cierre": inventario.fecha_cierre.isoformat()},
        )
        return Response(CabeceraInventarioSerializer(inventario).data)



class AprobarAjusteInventarioView(APIView):
    permission_classes = PERMISOS_CUADRATURA
    roles_permitidos = (ROL_ADMIN_GENERAL,)

    @transaction.atomic
    def post(self, request, pk, id_articulo):
        inventario = get_object_or_404(InventarioFisico.objects.select_for_update(), pk=pk)
        detalle = get_object_or_404(inventario.detalles, articulo_id=id_articulo)
        if detalle.ajuste_aplicado:
            return Response(DetalleConteoSerializer(detalle).data)
        if inventario.estado != InventarioFisico.FINALIZADO:
            return Response(
                {"detail": "Cierra el conteo antes de ajustar stock."},
                status=status.HTTP_409_CONFLICT,
            )
        if not detalle.diferencia_merma:
            raise serializers.ValidationError({"detail": "El artículo no tiene diferencias que ajustar."})

        serializer = AjusteInventarioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        articulo = Articulo.objects.select_for_update().get(pk=id_articulo)
        if articulo.stock_fisico != detalle.stock_sistema_esperado:
            return Response(
                {"detail": "El stock cambió desde el conteo. Registra un nuevo conteo antes de ajustar."},
                status=status.HTTP_409_CONFLICT,
            )

        motivo = serializer.validated_data["motivo"]
        movimiento = registrar_movimiento_bodega_especial(
            usuario=request.user,
            id_articulo=id_articulo,
            tipo_movimiento="AJUSTE_INVENTARIO",
            cantidad=detalle.diferencia_merma,
            motivo=f"Cuadratura #{inventario.pk}: {motivo}",
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        detalle.movimiento_ajuste = movimiento
        detalle.ajuste_aplicado = True
        detalle.save(update_fields=["movimiento_ajuste", "ajuste_aplicado"])
        auditar_conteo(
            request, entidad="detalles_inventario", registro=detalle.pk,
            accion="APROBAR_AJUSTE_INVENTARIO",
            nuevo={
                "id_inventario": inventario.pk,
                "id_movimiento_ajuste": movimiento.pk,
                "diferencia": str(detalle.diferencia_merma),
                "motivo": motivo,
            },
        )
        return Response(DetalleConteoSerializer(detalle).data)
