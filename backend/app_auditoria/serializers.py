"""Serializer de solo lectura para consulta de Bitácora Forense."""

from rest_framework import serializers
from .models import BitacoraAuditoria


class BitacoraAuditoriaSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.CharField(source="usuario.nombre_completo", read_only=True)
    usuario_rut = serializers.CharField(source="usuario.rut", read_only=True)

    class Meta:
        model = BitacoraAuditoria
        fields = [
            "id_bitacora",
            "fecha_hora",
            "usuario_nombre",
            "usuario_rut",
            "entidad_afectada",
            "id_registro_afectado",
            "accion",
            "valor_anterior_json",
            "valor_nuevo_json",
            "motivo",
            "ip_origen",
        ]
        read_only_fields = fields
