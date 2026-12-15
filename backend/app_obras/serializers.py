from decimal import Decimal

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from app_auth.models import Usuario
from app_auth.permissions import ROL_BODEGA, ROL_SUPERVISOR, ROL_TECNICO
from app_cardex.models import EgresoObra
from app_maestros.models import Cliente

from .models import HistorialEstadoObra, Obra
from .services import (
    calcular_resumen_financiero_obra,
    calcular_semaforo_presupuesto,
    obra_tiene_hoja_firmada,
    validar_requisitos_cierre_obra,
)


def usuarios_activos_por_rol(nombre_rol):
    return Usuario.objects.filter(activo=True, rol__activo=True, rol__nombre_rol=nombre_rol)


def _es_bodega(request) -> bool:
    return bool(request and getattr(getattr(request.user, "rol", None), "nombre_rol", None) == ROL_BODEGA)


class ObraDesktopSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="id_obra")
    code = serializers.CharField(source="codigo_obra")
    name = serializers.CharField(source="nombre_proyecto")
    client = serializers.CharField(source="cliente.razon_social")
    clientId = serializers.IntegerField(source="cliente_id", read_only=True)
    serviceType = serializers.CharField(source="tipo_servicio")
    location = serializers.CharField(source="ubicacion_planta")
    status = serializers.CharField(source="estado_actual")
    progress = serializers.SerializerMethodField()
    assignedTo = serializers.CharField(source="tecnico_responsable.nombre_completo", default="")
    supervisor = serializers.CharField(source="supervisor.nombre_completo", default="")
    manHours = serializers.DecimalField(
        source="horas_hombre_totales", max_digits=8, decimal_places=2, coerce_to_string=False
    )
    budget = serializers.SerializerMethodField()
    actualCost = serializers.SerializerMethodField()
    budgetConsumedPct = serializers.SerializerMethodField()
    budgetSemaphore = serializers.SerializerMethodField()

    class Meta:
        model = Obra
        fields = [
            "id",
            "code",
            "name",
            "client",
            "clientId",
            "serviceType",
            "location",
            "status",
            "progress",
            "assignedTo",
            "supervisor",
            "manHours",
            "budget",
            "actualCost",
            "budgetConsumedPct",
            "budgetSemaphore",
        ]

    def get_budget(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        return obra.presupuesto_asignado

    def get_actualCost(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        return obra.costo_acumulado_real

    def get_budgetConsumedPct(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        pct, _ = calcular_semaforo_presupuesto(obra.presupuesto_asignado, obra.costo_acumulado_real)
        return pct

    def get_budgetSemaphore(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        _, semaforo = calcular_semaforo_presupuesto(obra.presupuesto_asignado, obra.costo_acumulado_real)
        return semaforo

    def get_progress(self, obra):
        # La ficha de obra no almacena un porcentaje de avance.
        return None


class ObraDetalleSerializer(ObraDesktopSerializer):
    """Ficha extendida de obra con indicador de requisitos de cierre (RN-07) y margen."""

    supervisorId = serializers.IntegerField(source="supervisor_id", read_only=True)
    technicianId = serializers.IntegerField(source="tecnico_responsable_id", read_only=True, allow_null=True)
    createdAt = serializers.DateField(source="fecha_creacion", read_only=True)
    startDate = serializers.DateField(source="fecha_inicio", read_only=True, allow_null=True)
    estimatedEndDate = serializers.DateField(source="fecha_estimada_termino", read_only=True, allow_null=True)
    listMaterialValue = serializers.SerializerMethodField()
    estimatedMargin = serializers.SerializerMethodField()
    closureChecklist = serializers.SerializerMethodField()

    class Meta(ObraDesktopSerializer.Meta):
        fields = ObraDesktopSerializer.Meta.fields + [
            "supervisorId",
            "technicianId",
            "createdAt",
            "startDate",
            "estimatedEndDate",
            "listMaterialValue",
            "estimatedMargin",
            "closureChecklist",
        ]

    def get_listMaterialValue(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        return calcular_resumen_financiero_obra(obra)["valor_lista_materiales"]

    def get_estimatedMargin(self, obra):
        if _es_bodega(self.context.get("request")):
            return None
        return calcular_resumen_financiero_obra(obra)["margen_estimado"]

    def get_closureChecklist(self, obra):
        faltantes = validar_requisitos_cierre_obra(obra)
        return {
            "hasTechnician": obra.tecnico_responsable_id is not None,
            "hasManHours": obra.horas_hombre_totales > Decimal("0.00"),
            "hasCosts": obra.costo_acumulado_real > Decimal("0.00"),
            "hasSignedSheet": obra_tiene_hoja_firmada(obra.id_obra),
            "readyToFinalize": len(faltantes) == 0,
            "missingRequirements": faltantes,
        }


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
    presupuestoId = serializers.IntegerField(
        source="id_presupuesto", required=False, allow_null=True,
    )

    class Meta:
        model = Obra
        fields = [
            "code", "name", "clientId", "location", "serviceType",
            "supervisorId", "technicianId", "budget", "presupuestoId",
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
        id_presupuesto = attrs.get("id_presupuesto")
        if id_presupuesto is not None:
            # Import diferido para no acoplar `app_obras` a `app_presupuestos` en el módulo.
            from app_presupuestos.models import Presupuesto

            presupuesto = Presupuesto.objects.filter(pk=id_presupuesto).first()
            if presupuesto is None:
                raise serializers.ValidationError(
                    {"presupuestoId": "El presupuesto indicado no existe."}
                )
            if presupuesto.estado != "APROBADO":
                raise serializers.ValidationError(
                    {"presupuestoId": "Solo se puede vincular un presupuesto APROBADO."}
                )
            cliente = attrs.get("cliente")
            if cliente is not None and presupuesto.cliente_id != cliente.pk:
                raise serializers.ValidationError(
                    {"presupuestoId": "El presupuesto pertenece a otro cliente."}
                )
        return attrs


class ObraActualizacionSerializer(serializers.ModelSerializer):
    """Edición parcial controlada para obras abiertas (RN-10)."""

    name = serializers.CharField(source="nombre_proyecto", max_length=150, required=False)
    location = serializers.CharField(source="ubicacion_planta", max_length=200, required=False)
    serviceType = serializers.ChoiceField(source="tipo_servicio", choices=Obra.TIPOS_SERVICIO, required=False)
    supervisorId = serializers.PrimaryKeyRelatedField(
        source="supervisor", queryset=usuarios_activos_por_rol(ROL_SUPERVISOR), required=False
    )
    technicianId = serializers.PrimaryKeyRelatedField(
        source="tecnico_responsable",
        queryset=usuarios_activos_por_rol(ROL_TECNICO),
        required=False,
        allow_null=True,
    )
    manHours = serializers.DecimalField(
        source="horas_hombre_totales",
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
    )
    budget = serializers.DecimalField(
        source="presupuesto_asignado",
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
    )
    startDate = serializers.DateField(source="fecha_inicio", required=False, allow_null=True)
    estimatedEndDate = serializers.DateField(
        source="fecha_estimada_termino", required=False, allow_null=True
    )

    class Meta:
        model = Obra
        fields = [
            "name",
            "location",
            "serviceType",
            "supervisorId",
            "technicianId",
            "manHours",
            "budget",
            "startDate",
            "estimatedEndDate",
        ]

    def validate(self, attrs):
        if "status" in self.initial_data or "estado_actual" in self.initial_data:
            raise serializers.ValidationError(
                {"status": "Use el endpoint /status/ para cambiar el estado de la obra (RN-08)."}
            )
        return attrs


class CambioEstadoObraSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Obra.ESTADOS_OBRA)
    reason = serializers.CharField(max_length=1000, trim_whitespace=True)


class HistorialEstadoObraSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="id_historial_estado")
    previousStatus = serializers.CharField(source="estado_anterior", allow_null=True)
    newStatus = serializers.CharField(source="estado_nuevo")
    reason = serializers.CharField(source="justificacion_cambio")
    changedBy = serializers.CharField(source="usuario.nombre_completo")
    changedAt = serializers.DateTimeField(source="fecha_transicion")

    class Meta:
        model = HistorialEstadoObra
        fields = ["id", "previousStatus", "newStatus", "reason", "changedBy", "changedAt"]


class EgresoObraResumenSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="id_egreso_obra")
    sku = serializers.CharField(source="articulo.codigo_sku")
    itemName = serializers.CharField(source="articulo.nombre")
    quantity = serializers.DecimalField(
        source="cantidad_despachada", max_digits=12, decimal_places=2, coerce_to_string=False
    )
    pmpCost = serializers.SerializerMethodField()
    listValue = serializers.SerializerMethodField()
    receiver = serializers.CharField(source="receptor_nombre", allow_null=True)
    dispatchedAt = serializers.DateTimeField(source="fecha_despacho")

    class Meta:
        model = EgresoObra
        fields = ["id", "sku", "itemName", "quantity", "pmpCost", "listValue", "receiver", "dispatchedAt"]

    def get_pmpCost(self, egreso):
        if _es_bodega(self.context.get("request")):
            return None
        return egreso.costo_imputado_pmp

    def get_listValue(self, egreso):
        if _es_bodega(self.context.get("request")):
            return None
        return egreso.valor_imputado_lista
