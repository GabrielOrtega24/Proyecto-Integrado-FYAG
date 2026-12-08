"""Serializers del módulo de Presupuestos (CU-10)."""

from decimal import Decimal

from rest_framework import serializers

from app_maestros.models import Cliente

from .models import Presupuesto


def _validar_cliente_activo(cliente: Cliente) -> Cliente:
    if not cliente.activo:
        raise serializers.ValidationError("El cliente seleccionado está inactivo.")
    return cliente


class PresupuestoBaseSerializer(serializers.Serializer):
    """Campos comunes de entrada para creación y edición de presupuestos."""

    cliente = serializers.PrimaryKeyRelatedField(queryset=Cliente.objects.all())
    monto_estimado_neto = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.00")
    )
    margen_esperado_pct = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
    )
    observaciones = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    def validate_cliente(self, valor):
        return _validar_cliente_activo(valor)


class PresupuestoCreacionSerializer(PresupuestoBaseSerializer):
    """Todos los campos obligatorios (salvo observaciones)."""


class PresupuestoActualizacionSerializer(PresupuestoBaseSerializer):
    """Edición parcial de un borrador: todos los campos opcionales."""

    cliente = serializers.PrimaryKeyRelatedField(queryset=Cliente.objects.all(), required=False)
    monto_estimado_neto = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.00"), required=False
    )
    margen_esperado_pct = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        required=False,
    )


class ResolverPresupuestoSerializer(serializers.Serializer):
    """Resolución de un presupuesto PENDIENTE."""

    estado = serializers.ChoiceField(choices=["APROBADO", "RECHAZADO"])
    motivo = serializers.CharField()


class PresupuestoSerializer(serializers.ModelSerializer):
    """Representación de lectura de un presupuesto (lista y detalle)."""

    cliente_id = serializers.IntegerField(source="cliente.id_cliente", read_only=True)
    cliente_razon_social = serializers.CharField(source="cliente.razon_social", read_only=True)
    usuario_emisor_nombre = serializers.CharField(
        source="usuario_emisor.nombre_completo", read_only=True
    )

    class Meta:
        model = Presupuesto
        fields = [
            "id_presupuesto",
            "codigo_presupuesto",
            "cliente_id",
            "cliente_razon_social",
            "usuario_emisor_nombre",
            "fecha_emision",
            "monto_estimado_neto",
            "margen_esperado_pct",
            "estado",
            "observaciones",
        ]
