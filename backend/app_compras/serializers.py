from decimal import Decimal

from rest_framework import serializers

from .borradores import TIPOS_COMPRA_AFECTA, calcular_compra_afecta


class LineaCompraSerializer(serializers.Serializer):
    id_articulo = serializers.IntegerField(min_value=1, max_value=2147483647)
    cantidad = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    precio_unitario_lista = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0")
    )
    desc_1_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"),
        max_value=Decimal("100"), default=Decimal("0"),
    )
    desc_2_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"),
        max_value=Decimal("100"), default=Decimal("0"),
    )
    desc_3_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"),
        max_value=Decimal("100"), default=Decimal("0"),
    )


class CompraBorradorSerializer(serializers.Serializer):
    tipo_doc = serializers.ChoiceField(choices=TIPOS_COMPRA_AFECTA, default="FACTURA")
    id_proveedor = serializers.IntegerField(min_value=1, max_value=2147483647)
    folio_documento = serializers.CharField(max_length=40)
    fecha_emision = serializers.DateField()
    fecha_vencimiento = serializers.DateField(required=False, allow_null=True)
    descuento_general_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"),
        max_value=Decimal("100"), default=Decimal("0"),
    )
    desc_pronto_pago_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"),
        max_value=Decimal("100"), default=Decimal("0"),
    )
    lineas = LineaCompraSerializer(many=True, allow_empty=False, max_length=100)
    ids_guias = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=2147483647),
        required=False, allow_empty=False, max_length=50,
    )

    def validate(self, attrs):
        ids_guias = attrs.get("ids_guias")
        if ids_guias:
            if attrs["tipo_doc"] != "FACTURA":
                raise serializers.ValidationError({"ids_guias": "Solo una factura puede asociar guías."})
            if len(ids_guias) != len(set(ids_guias)):
                raise serializers.ValidationError({"ids_guias": "Cada guía debe aparecer una sola vez."})
        fecha_vencimiento = attrs.get("fecha_vencimiento")
        if fecha_vencimiento and fecha_vencimiento < attrs["fecha_emision"]:
            raise serializers.ValidationError(
                {"fecha_vencimiento": "Debe ser igual o posterior a la fecha de emisión."}
            )
        try:
            return calcular_compra_afecta(attrs)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from error


class CompraResumenSerializer(serializers.Serializer):
    tipo_doc = serializers.ChoiceField(choices=TIPOS_COMPRA_AFECTA)
    ids_guias = serializers.ListField(child=serializers.IntegerField(), required=False)
    id_factura_conciliada = serializers.IntegerField(required=False)
    id_documento_compra = serializers.IntegerField()
    folio_documento = serializers.CharField()
    proveedor = serializers.CharField()
    fecha_emision = serializers.DateField()
    estado_documento = serializers.CharField()
    subtotal_neto = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_neto_final = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_iva_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_total = serializers.DecimalField(max_digits=14, decimal_places=2)
