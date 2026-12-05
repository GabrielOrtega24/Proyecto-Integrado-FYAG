from decimal import Decimal

from rest_framework import serializers

from .models import MovimientoCardex


class MovimientoInventarioSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_movimiento")
    date = serializers.DateTimeField(source="fecha_hora")
    item = serializers.CharField(source="articulo.nombre")
    type = serializers.CharField(source="tipo_movimiento")
    quantity = serializers.DecimalField(
        source="cantidad", max_digits=12, decimal_places=2, coerce_to_string=False
    )
    reference = serializers.SerializerMethodField()
    work = serializers.CharField(source="obra.codigo_obra", allow_null=True, default=None)
    user = serializers.CharField(source="usuario.nombre_completo")

    class Meta:
        model = MovimientoCardex
        fields = ["id", "date", "item", "type", "quantity", "reference", "work", "user"]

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
