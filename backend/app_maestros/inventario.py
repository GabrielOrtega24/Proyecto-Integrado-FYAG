from decimal import Decimal

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Articulo, Categoria


class ArticuloInventarioSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_articulo", read_only=True)
    sku = serializers.CharField(
        source="codigo_sku",
        max_length=50,
        validators=[UniqueValidator(queryset=Articulo.objects.all())],
    )
    name = serializers.CharField(source="nombre", max_length=150)
    category = serializers.CharField(source="categoria.nombre", read_only=True)
    categoryId = serializers.PrimaryKeyRelatedField(
        source="categoria", queryset=Categoria.objects.filter(activo=True), write_only=True
    )
    stock = serializers.DecimalField(
        source="stock_fisico", max_digits=12, decimal_places=2,
        coerce_to_string=False, read_only=True,
    )
    stockComprometido = serializers.DecimalField(
        source="stock_comprometido", max_digits=12, decimal_places=2,
        coerce_to_string=False, read_only=True,
    )
    stockDisponible = serializers.DecimalField(
        source="stock_disponible", max_digits=12, decimal_places=2,
        coerce_to_string=False, read_only=True,
    )
    stockStatus = serializers.CharField(source="estado_stock", read_only=True)
    minimumStock = serializers.DecimalField(
        source="stock_minimo_critico", max_digits=12, decimal_places=2,
        coerce_to_string=False, min_value=Decimal("0"),
    )
    unit = serializers.CharField(source="unidad_medida", max_length=20)
    location = serializers.CharField(source="ubicacion_bodega", max_length=60)
    active = serializers.BooleanField(source="activo", required=False, default=True)
    image = serializers.FileField(write_only=True, required=False)

    class Meta:
        model = Articulo
        fields = [
            "id", "sku", "name", "category", "categoryId", "stock",
            "stockComprometido", "stockDisponible", "stockStatus", "minimumStock",
            "unit", "location", "active", "image",
        ]

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save(update_fields=validated_data.keys())
        return instance

    def validate_image(self, value):
        raise serializers.ValidationError(
            "El catálogo todavía no admite almacenar imágenes de artículos."
        )


class ReservaStockComprometidoSerializer(serializers.Serializer):
    """Entrada de la reserva manual de Bodega sobre un artículo."""

    stock_comprometido = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00"),
    )
    motivo = serializers.CharField(max_length=200)

    def validate_motivo(self, value):
        motivo = (value or "").strip()
        if len(motivo) < 5:
            raise serializers.ValidationError(
                "Explica el motivo de la reserva (mínimo 5 caracteres)."
            )
        return motivo


class CategoriaInventarioSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_categoria", read_only=True)
    name = serializers.CharField(
        source="nombre",
        max_length=80,
        validators=[
            UniqueValidator(
                queryset=Categoria.objects.all(),
                message="Ya existe una categoría con este nombre.",
            )
        ],
    )
    codigoPrefijo = serializers.CharField(
        source="codigo_prefijo",
        max_length=10,
        validators=[
            UniqueValidator(
                queryset=Categoria.objects.all(),
                message="Ya existe una categoría con este prefijo.",
            )
        ],
    )
    descripcion = serializers.CharField(
        max_length=200, required=False, allow_blank=True, allow_null=True
    )
    active = serializers.BooleanField(source="activo", required=False, default=True)

    class Meta:
        model = Categoria
        fields = ["id", "name", "codigoPrefijo", "descripcion", "active"]
