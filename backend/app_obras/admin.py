from django.contrib import admin

from .models import HistorialEstadoObra, Obra


@admin.register(Obra)
class ObraAdmin(admin.ModelAdmin):
    list_display = (
        "codigo_obra",
        "nombre_proyecto",
        "cliente",
        "tipo_servicio",
        "estado_actual",
        "presupuesto_asignado",
        "costo_acumulado_real",
    )
    list_filter = ("estado_actual", "tipo_servicio")
    search_fields = ("codigo_obra", "nombre_proyecto", "cliente__razon_social")


@admin.register(HistorialEstadoObra)
class HistorialEstadoObraAdmin(admin.ModelAdmin):
    list_display = ("obra", "estado_anterior", "estado_nuevo", "usuario", "fecha_transicion")
    list_filter = ("estado_nuevo",)
    readonly_fields = (
        "obra",
        "usuario",
        "estado_anterior",
        "estado_nuevo",
        "justificacion_cambio",
        "fecha_transicion",
    )
