from decimal import Decimal

from rest_framework import serializers

from .models import MovimientoCardex, ReversaCardex
from .services import TIPOS_MOVIMIENTO_ESPECIAL


class MovimientoInventarioSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_movimiento")
    date = serializers.DateTimeField(source="fecha_hora")
    item = serializers.CharField(source="articulo.nombre")
    type = serializers.CharField(source="tipo_movimiento")
    quantity = serializers.DecimalField(
        source="cantidad", max_digits=12, decimal_places=2, coerce_to_string=False
    )
    balanceAfter = serializers.DecimalField(
        source="saldo_stock_resultante", max_digits=12, decimal_places=2, coerce_to_string=False
    )
    reference = serializers.SerializerMethodField()
    work = serializers.CharField(source="obra.codigo_obra", allow_null=True, default=None)
    user = serializers.CharField(source="usuario.nombre_completo")
    notes = serializers.CharField(source="observaciones", allow_null=True, default=None)

    class Meta:
        model = MovimientoCardex
        fields = [
            "id",
            "date",
            "item",
            "type",
            "quantity",
            "balanceAfter",
            "reference",
            "work",
            "user",
            "notes",
        ]

    def get_reference(self, movimiento):
        if movimiento.id_documento_compra is not None:
            return f"Compra #{movimiento.id_documento_compra}"
        if movimiento.obra_id is not None:
            return movimiento.obra.codigo_obra
        return movimiento.destino_uso_interno or f"Movimiento #{movimiento.pk}"


class DespachoObraSerializer(serializers.Serializer):
    id_articulo = serializers.IntegerField(min_value=1)
    id_obra = serializers.IntegerField(min_value=1)
    cantidad = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    receptor_nombre = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True
    )


class MovimientoEspecialSerializer(serializers.Serializer):
    id_articulo = serializers.IntegerField(min_value=1)
    tipo_movimiento = serializers.ChoiceField(choices=[(t, t) for t in TIPOS_MOVIMIENTO_ESPECIAL])
    cantidad = serializers.DecimalField(max_digits=12, decimal_places=2)
    motivo = serializers.CharField(max_length=500, trim_whitespace=True)
    destino_uso_interno = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True
    )
    id_obra = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class SolicitudReversaSerializer(serializers.Serializer):
    id_movimiento_orig = serializers.IntegerField(min_value=1)
    motivo = serializers.CharField(max_length=1000, trim_whitespace=True)


class ResolucionReversaSerializer(serializers.Serializer):
    aprobar = serializers.BooleanField()
    observacion = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, allow_null=True
    )


class ReversaCardexSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="id_reversa")
    originalMovementId = serializers.IntegerField(source="movimiento_original_id")
    compensatoryMovementId = serializers.IntegerField(
        source="movimiento_compensatorio_id", allow_null=True
    )
    sku = serializers.CharField(source="movimiento_original.articulo.codigo_sku")
    itemName = serializers.CharField(source="movimiento_original.articulo.nombre")
    originalType = serializers.CharField(source="movimiento_original.tipo_movimiento")
    originalQuantity = serializers.DecimalField(
        source="movimiento_original.cantidad",
        max_digits=12,
        decimal_places=2,
        coerce_to_string=False,
    )
    reason = serializers.CharField(source="motivo_obligatorio")
    status = serializers.CharField(source="estado_reversa")
    requestedBy = serializers.CharField(source="usuario_solicitante.nombre_completo")
    authorizedBy = serializers.CharField(
        source="admin_autorizador.nombre_completo", allow_null=True, default=None
    )
    requestedAt = serializers.DateTimeField(source="fecha_solicitud")
    resolvedAt = serializers.DateTimeField(source="fecha_resolucion", allow_null=True)

    class Meta:
        model = ReversaCardex
        fields = [
            "id",
            "originalMovementId",
            "compensatoryMovementId",
            "sku",
            "itemName",
            "originalType",
            "originalQuantity",
            "reason",
            "status",
            "requestedBy",
            "authorizedBy",
            "requestedAt",
            "resolvedAt",
        ]
