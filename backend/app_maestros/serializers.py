"""
Serializers diferenciados por perfil (RN-15 / Ley N° 21.719 Privacy by Design):
`ArticuloTecnicoSerializer` excluye programáticamente costos PMP y precios de lista.
"""

from rest_framework import serializers
from .models import Articulo


class ArticuloAdminSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    stock_disponible = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Articulo
        fields = [
            "id_articulo",
            "categoria",
            "categoria_nombre",
            "codigo_sku",
            "codigo_barras",
            "nombre",
            "unidad_medida",
            "sector_bodega",
            "ubicacion_bodega",
            "stock_fisico",
            "stock_comprometido",
            "stock_disponible",
            "stock_minimo_critico",
            "ultimo_costo_compra",
            "costo_promedio_pmp",
            "precio_lista",
            "fecha_ultima_actualizacion_precio",
            "activo",
        ]


class ArticuloTecnicoSerializer(serializers.ModelSerializer):
    """
    RN-15: Oculta programáticamente `ultimo_costo_compra`, `costo_promedio_pmp`
    y `precio_lista` al perfil Técnico de Terreno (PWA).
    """

    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    stock_disponible = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Articulo
        fields = [
            "id_articulo",
            "categoria_nombre",
            "codigo_sku",
            "codigo_barras",
            "nombre",
            "unidad_medida",
            "sector_bodega",
            "ubicacion_bodega",
            "stock_fisico",
            "stock_disponible",
        ]
