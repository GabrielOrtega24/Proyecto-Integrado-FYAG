from decimal import Decimal

from rest_framework import serializers

from app_auth.permissions import ROL_TECNICO
from app_auth.validators import validar_rut_chileno
from app_maestros.models import Cliente
from app_obras.models import Obra

from .models import (
    Checklist,
    ConsumoMaterial,
    Evidencia,
    HojaServicio,
    RequerimientoTerreno,
)


class ObraTecnicoSerializer(serializers.ModelSerializer):
    """RN-15: Vista móvil de obras asignadas sin costos, presupuestos ni márgenes."""

    id = serializers.IntegerField(source="id_obra")
    code = serializers.CharField(source="codigo_obra")
    name = serializers.CharField(source="nombre_proyecto")
    client = serializers.CharField(source="cliente.razon_social")
    clientId = serializers.IntegerField(source="cliente_id", read_only=True)
    location = serializers.CharField(source="ubicacion_planta")
    serviceType = serializers.CharField(source="tipo_servicio")
    status = serializers.CharField(source="estado_actual")
    createdAt = serializers.DateField(source="fecha_creacion")
    assignedTo = serializers.SerializerMethodField()

    class Meta:
        model = Obra
        fields = [
            "id", "code", "name", "client", "clientId", "location",
            "serviceType", "status", "createdAt", "assignedTo",
        ]

    def get_assignedTo(self, obj) -> str:
        tecnico = obj.tecnico_responsable
        return tecnico.nombre_completo if tecnico else ""


class ChecklistInputSerializer(serializers.Serializer):
    tipo_equipo_frigorifico = serializers.CharField(max_length=80)
    respuestas_botones_json = serializers.DictField()
    aprobado_operativo = serializers.BooleanField(required=False)

    def validate_respuestas_botones_json(self, value):
        if not value:
            raise serializers.ValidationError("El checklist debe incluir al menos un parámetro evaluado.")
        return value


class ConsumoMaterialInputSerializer(serializers.Serializer):
    id_articulo = serializers.IntegerField(min_value=1)
    cantidad_utilizada = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )


class EvidenciaInputSerializer(serializers.Serializer):
    tipo_evidencia = serializers.ChoiceField(choices=Evidencia.TIPOS_EVIDENCIA)
    s3_object_key_uri = serializers.CharField(max_length=255)
    hash_sha256_integridad = serializers.CharField(min_length=64, max_length=64)
    peso_kb = serializers.IntegerField(min_value=1)
    firmante_nombre = serializers.CharField(max_length=120, required=False, allow_blank=True, allow_null=True)
    firmante_rut = serializers.CharField(max_length=15, required=False, allow_blank=True, allow_null=True)

    def validate(self, attrs):
        if attrs["tipo_evidencia"] == "FOTO_WEBP" and attrs["peso_kb"] > 300:
            raise serializers.ValidationError(
                {"peso_kb": "RNF-03: Las fotografías WebP deben pesar menos de 300 KB."}
            )
        if attrs["tipo_evidencia"] == "FIRMA_PNG":
            if not (attrs.get("firmante_nombre") or "").strip() or not attrs.get("firmante_rut"):
                raise serializers.ValidationError(
                    {"firmante_rut": "La firma digital exige nombre y RUT del receptor (Ley N° 19.799)."}
                )
            attrs["firmante_rut"] = validar_rut_chileno(attrs["firmante_rut"])
        elif attrs.get("firmante_rut"):
            attrs["firmante_rut"] = validar_rut_chileno(attrs["firmante_rut"])
        return attrs


class HojaServicioCreacionSerializer(serializers.Serializer):
    id_obra = serializers.IntegerField(min_value=1)
    uuid_offline_pwa = serializers.UUIDField(required=False)
    fecha_inicio = serializers.DateTimeField(required=False)
    fecha_termino = serializers.DateTimeField(required=False, allow_null=True)
    horas_hombre_registradas = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=Decimal("0.00"), default=Decimal("0.00")
    )
    gps_latitud = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal("-90"),
        max_value=Decimal("90"),
        required=False,
        allow_null=True,
    )
    gps_longitud = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal("-180"),
        max_value=Decimal("180"),
        required=False,
        allow_null=True,
    )
    sincronizado_offline = serializers.BooleanField(default=False)
    observaciones = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    checklists = ChecklistInputSerializer(many=True, required=False, default=list)
    consumos = ConsumoMaterialInputSerializer(many=True, required=False, default=list)
    evidencias = EvidenciaInputSerializer(many=True, required=False, default=list)

    def validate(self, attrs):
        inicio = attrs.get("fecha_inicio")
        termino = attrs.get("fecha_termino")
        if inicio and termino and termino < inicio:
            raise serializers.ValidationError(
                {"fecha_termino": "La fecha de término no puede ser anterior al inicio."}
            )
        return attrs


class ChecklistDetalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Checklist
        fields = [
            "id_checklist",
            "tipo_equipo_frigorifico",
            "respuestas_botones_json",
            "aprobado_operativo",
            "fecha_registro",
        ]


class ConsumoMaterialDetalleSerializer(serializers.ModelSerializer):
    id_articulo = serializers.IntegerField(source="articulo_id", read_only=True)
    sku = serializers.CharField(source="articulo.codigo_sku", read_only=True)
    articulo_nombre = serializers.CharField(source="articulo.nombre", read_only=True)
    obra_codigo = serializers.CharField(source="hoja_servicio.obra.codigo_obra", read_only=True)
    resuelto_por = serializers.SerializerMethodField()
    id_movimiento_resolucion = serializers.IntegerField(
        source="movimiento_resolucion_id", read_only=True
    )

    def get_resuelto_por(self, obj):
        if not obj.usuario_resolucion_id:
            return None
        return obj.usuario_resolucion.nombre_completo

    class Meta:
        model = ConsumoMaterial
        fields = [
            "id_consumo",
            "id_articulo",
            "sku",
            "articulo_nombre",
            "obra_codigo",
            "cantidad_utilizada",
            "alerta_discrepancia_stock",
            "observacion_discrepancia",
            "estado_discrepancia",
            "fecha_resolucion",
            "motivo_resolucion",
            "resuelto_por",
            "id_movimiento_resolucion",
        ]


class ResolucionDiscrepanciaSerializer(serializers.Serializer):
    """Decisión de Bodega sobre una discrepancia RN-19."""

    ACCIONES = [
        ("REGISTRAR_CONSUMO", "Registrar el consumo real"),
        ("RECHAZAR", "Rechazar la discrepancia"),
    ]

    accion = serializers.ChoiceField(choices=ACCIONES)
    motivo = serializers.CharField(max_length=200)

    def validate_motivo(self, value):
        limpio = (value or "").strip()
        if len(limpio) < 5:
            raise serializers.ValidationError(
                "Explica el motivo de la resolución (mínimo 5 caracteres)."
            )
        return limpio


class EvidenciaDetalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evidencia
        fields = [
            "id_evidencia",
            "tipo_evidencia",
            "s3_object_key_uri",
            "hash_sha256_integridad",
            "peso_kb",
            "firmante_nombre",
            "firmante_rut",
            "fecha_subida",
        ]


class HojaServicioDetalleSerializer(serializers.ModelSerializer):
    id_obra = serializers.IntegerField(source="obra_id", read_only=True)
    obra_codigo = serializers.CharField(source="obra.codigo_obra", read_only=True)
    obra_nombre = serializers.CharField(source="obra.nombre_proyecto", read_only=True)
    id_tecnico = serializers.IntegerField(source="tecnico_id", read_only=True)
    tecnico_nombre = serializers.CharField(source="tecnico.nombre_completo", read_only=True)
    checklists = ChecklistDetalleSerializer(many=True, read_only=True)
    consumos = ConsumoMaterialDetalleSerializer(many=True, read_only=True)
    evidencias = EvidenciaDetalleSerializer(many=True, read_only=True)

    class Meta:
        model = HojaServicio
        fields = [
            "id_hoja_servicio",
            "id_obra",
            "obra_codigo",
            "obra_nombre",
            "id_tecnico",
            "tecnico_nombre",
            "uuid_offline_pwa",
            "fecha_inicio",
            "fecha_termino",
            "horas_hombre_registradas",
            "gps_latitud",
            "gps_longitud",
            "sincronizado_offline",
            "observaciones",
            "checklists",
            "consumos",
            "evidencias",
        ]


class SubidaEvidenciaSerializer(serializers.Serializer):
    tipo_evidencia = serializers.ChoiceField(choices=Evidencia.TIPOS_EVIDENCIA)
    archivo = serializers.FileField(required=False)
    s3_object_key_uri = serializers.CharField(max_length=255, required=False, allow_blank=True)
    hash_sha256_integridad = serializers.CharField(max_length=64, required=False, allow_blank=True)
    peso_kb = serializers.IntegerField(min_value=1, required=False)
    firmante_nombre = serializers.CharField(max_length=120, required=False, allow_blank=True, allow_null=True)
    firmante_rut = serializers.CharField(max_length=15, required=False, allow_blank=True, allow_null=True)
    # CU-12: correo opcional del cliente para despachar el comprobante al firmar.
    email_cliente = serializers.EmailField(required=False, allow_blank=True)


class RequerimientoTerrenoSerializer(serializers.ModelSerializer):
    """Salida: el levantamiento con su estado y la cotización generada."""

    id = serializers.IntegerField(source="id_requerimiento", read_only=True)
    cliente_id = serializers.IntegerField(read_only=True)
    cliente_nombre = serializers.CharField(source="cliente.razon_social", read_only=True)
    obra_id = serializers.IntegerField(read_only=True)
    obra_codigo = serializers.SerializerMethodField()
    solicitante_nombre = serializers.CharField(
        source="solicitante.nombre_completo", read_only=True
    )
    presupuesto_id = serializers.IntegerField(read_only=True)
    presupuesto_codigo = serializers.SerializerMethodField()
    resuelto_por = serializers.SerializerMethodField()

    class Meta:
        model = RequerimientoTerreno
        fields = [
            "id",
            "cliente_id",
            "cliente_nombre",
            "obra_id",
            "obra_codigo",
            "titulo",
            "descripcion",
            "prioridad",
            "monto_estimado",
            "estado",
            "solicitante_nombre",
            "presupuesto_id",
            "presupuesto_codigo",
            "resuelto_por",
            "fecha_resolucion",
            "motivo_resolucion",
            "creado_en",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request and request.user.rol.nombre_rol == ROL_TECNICO:
            fields.pop("monto_estimado")
        return fields

    def get_obra_codigo(self, obj):
        return obj.obra.codigo_obra if obj.obra_id else None

    def get_presupuesto_codigo(self, obj):
        return obj.presupuesto.codigo_presupuesto if obj.presupuesto_id else None

    def get_resuelto_por(self, obj):
        return obj.usuario_resolucion.nombre_completo if obj.usuario_resolucion_id else None


class CreacionRequerimientoSerializer(serializers.Serializer):
    """Entrada del levantamiento en terreno."""

    cliente = serializers.PrimaryKeyRelatedField(queryset=Cliente.objects.all())
    obra = serializers.PrimaryKeyRelatedField(
        queryset=Obra.objects.all(), required=False, allow_null=True
    )
    titulo = serializers.CharField(max_length=120)
    descripcion = serializers.CharField()
    prioridad = serializers.ChoiceField(
        choices=RequerimientoTerreno.PRIORIDADES, required=False, default="MEDIA"
    )
    monto_estimado = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.00"),
        required=False, allow_null=True,
    )

    def validate_titulo(self, value):
        limpio = (value or "").strip()
        if len(limpio) < 5:
            raise serializers.ValidationError("Describe el requerimiento en el título (mínimo 5 caracteres).")
        return limpio

    def validate_descripcion(self, value):
        limpio = (value or "").strip()
        if len(limpio) < 10:
            raise serializers.ValidationError("Detalla el requerimiento (mínimo 10 caracteres).")
        return limpio

    def validate(self, attrs):
        obra = attrs.get("obra")
        if obra and obra.cliente_id != attrs["cliente"].pk:
            raise serializers.ValidationError(
                {"obra": "La obra indicada no pertenece al cliente seleccionado."}
            )
        return attrs


class CotizarRequerimientoSerializer(serializers.Serializer):
    """Entrada de la conversión a cotización (presupuesto en BORRADOR)."""

    monto_estimado_neto = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.00")
    )
    margen_esperado_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0.00"),
        max_value=Decimal("100.00"), required=False, default=Decimal("0.00"),
    )
    observaciones = serializers.CharField(required=False, allow_blank=True)


class RechazoRequerimientoSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=200)

    def validate_motivo(self, value):
        limpio = (value or "").strip()
        if len(limpio) < 5:
            raise serializers.ValidationError("Explica el motivo del rechazo (mínimo 5 caracteres).")
        return limpio

