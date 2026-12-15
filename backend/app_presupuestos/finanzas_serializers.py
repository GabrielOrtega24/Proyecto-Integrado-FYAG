"""Serializers de Finanzas / Cobranzas (CU-10), dentro de `app_presupuestos`."""

from decimal import Decimal

from rest_framework import serializers

from .models import Pago


class RegistrarAbonoBaseSerializer(serializers.Serializer):
    """Datos comunes de un abono (monto, medio y comprobante)."""

    monto_pagado = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01")
    )
    fecha_pago = serializers.DateField(required=False, allow_null=True)
    medio_pago = serializers.CharField(max_length=40)
    comprobante_ref = serializers.CharField(
        max_length=80, required=False, allow_blank=True, allow_null=True
    )
    observaciones = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    idempotency_key = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )


class RegistrarPagoProveedorSerializer(RegistrarAbonoBaseSerializer):
    """Abono a un documento de compra (CxP)."""


class RegistrarCobroClienteSerializer(RegistrarAbonoBaseSerializer):
    """Abono de un cliente contra una obra (CxC)."""


class CuentaPorPagarSerializer(serializers.Serializer):
    """Fila de cuentas por pagar con saldo calculado."""

    id_documento_compra = serializers.IntegerField()
    tipo_doc = serializers.CharField()
    folio_documento = serializers.CharField()
    proveedor = serializers.CharField()
    fecha_emision = serializers.DateField(allow_null=True)
    fecha_vencimiento = serializers.DateField(allow_null=True)
    monto_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_notas_credito = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_pagado = serializers.DecimalField(max_digits=14, decimal_places=2)
    saldo_pendiente = serializers.DecimalField(max_digits=14, decimal_places=2)
    estado_pago = serializers.CharField()


class CuentaPorCobrarSerializer(serializers.Serializer):
    """Fila de cuentas por cobrar con saldo calculado."""

    id_obra = serializers.IntegerField()
    codigo_obra = serializers.CharField()
    nombre_proyecto = serializers.CharField()
    cliente = serializers.CharField()
    estado_actual = serializers.CharField()
    monto_a_cobrar = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_cobrado = serializers.DecimalField(max_digits=14, decimal_places=2)
    saldo_pendiente = serializers.DecimalField(max_digits=14, decimal_places=2)


class PagoSerializer(serializers.ModelSerializer):
    id_obra = serializers.IntegerField(source="obra_id", read_only=True)

    class Meta:
        model = Pago
        fields = [
            "id_pago",
            "tipo_flujo",
            "id_documento_compra",
            "id_obra",
            "monto_pagado",
            "fecha_pago",
            "medio_pago",
            "comprobante_ref",
            "observaciones",
        ]
