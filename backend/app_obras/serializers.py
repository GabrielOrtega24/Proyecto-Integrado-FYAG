from decimal import Decimal

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from app_auth.models import Usuario
from app_auth.permissions import ROL_BODEGA, ROL_SUPERVISOR, ROL_TECNICO
from app_maestros.models import Cliente

from .models import Obra


def usuarios_activos_por_rol(nombre_rol):
    return Usuario.objects.filter(activo=True, rol__activo=True, rol__nombre_rol=nombre_rol)


class ObraDesktopSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_obra")
    code = serializers.CharField(source="codigo_obra")
    name = serializers.CharField(source="nombre_proyecto")
    client = serializers.CharField(source="cliente.razon_social")
    status = serializers.CharField(source="estado_actual")
    progress = serializers.SerializerMethodField()
    assignedTo = serializers.CharField(source="tecnico_responsable.nombre_completo", default="")
    budget = serializers.SerializerMethodField()

    class Meta:
        model = Obra
        fields = ["id", "code", "name", "client", "status", "progress", "assignedTo", "budget"]

    def get_budget(self, obra):
        if self.context["request"].user.rol.nombre_rol == ROL_BODEGA:
            return None
        return obra.presupuesto_asignado

    def get_progress(self, obra):
        # La ficha de obra no almacena un porcentaje de avance.
        return None


class ObraCreacionSerializer(serializers.ModelSerializer):
    code = serializers.CharField(
        source="codigo_obra",
        max_length=30,
        validators=[UniqueValidator(queryset=Obra.objects.all())],
    )
    name = serializers.CharField(source="nombre_proyecto", max_length=150)
    clientId = serializers.PrimaryKeyRelatedField(
        source="cliente", queryset=Cliente.objects.filter(activo=True)
    )
    location = serializers.CharField(source="ubicacion_planta", max_length=200)
    serviceType = serializers.ChoiceField(source="tipo_servicio", choices=Obra.TIPOS_SERVICIO)
    supervisorId = serializers.PrimaryKeyRelatedField(
        source="supervisor", queryset=usuarios_activos_por_rol(ROL_SUPERVISOR), required=False
    )
    technicianId = serializers.PrimaryKeyRelatedField(
        source="tecnico_responsable", queryset=usuarios_activos_por_rol(ROL_TECNICO),
        required=False, allow_null=True,
    )
    budget = serializers.DecimalField(
        source="presupuesto_asignado", max_digits=14, decimal_places=2,
        min_value=Decimal("0"), required=False,
    )

    class Meta:
        model = Obra
        fields = [
            "code", "name", "clientId", "location", "serviceType",
            "supervisorId", "technicianId", "budget",
        ]

    def validate(self, attrs):
        usuario = self.context["request"].user
        if usuario.rol.nombre_rol == ROL_SUPERVISOR:
            if attrs.get("supervisor", usuario) != usuario:
                raise serializers.ValidationError(
                    {"supervisorId": "Un supervisor solo puede asignarse sus propias obras."}
                )
            if "presupuesto_asignado" in attrs:
                raise serializers.ValidationError(
                    {"budget": "Solo Administración puede asignar el presupuesto desde esta vista."}
                )
            attrs["supervisor"] = usuario
        elif "supervisor" not in attrs:
            raise serializers.ValidationError({"supervisorId": "Selecciona el supervisor responsable."})
        if "status" in self.initial_data:
            raise serializers.ValidationError({"status": "Una obra nueva siempre comienza en proceso."})
        return attrs
