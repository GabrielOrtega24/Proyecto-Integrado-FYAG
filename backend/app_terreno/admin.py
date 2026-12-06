from django.contrib import admin

from .models import Checklist, ConsumoMaterial, Evidencia, HojaServicio


@admin.register(HojaServicio)
class HojaServicioAdmin(admin.ModelAdmin):
    list_display = (
        "id_hoja_servicio",
        "obra",
        "tecnico",
        "horas_hombre_registradas",
        "sincronizado_offline",
        "fecha_inicio",
    )
    list_filter = ("sincronizado_offline",)
    search_fields = ("obra__codigo_obra", "tecnico__nombre_completo", "uuid_offline_pwa")


@admin.register(ConsumoMaterial)
class ConsumoMaterialAdmin(admin.ModelAdmin):
    list_display = (
        "id_consumo",
        "hoja_servicio",
        "articulo",
        "cantidad_utilizada",
        "alerta_discrepancia_stock",
    )
    list_filter = ("alerta_discrepancia_stock",)


@admin.register(Evidencia)
class EvidenciaAdmin(admin.ModelAdmin):
    list_display = ("id_evidencia", "hoja_servicio", "tipo_evidencia", "peso_kb", "firmante_rut", "fecha_subida")
    list_filter = ("tipo_evidencia",)


@admin.register(Checklist)
class ChecklistAdmin(admin.ModelAdmin):
    list_display = ("id_checklist", "hoja_servicio", "tipo_equipo_frigorifico", "aprobado_operativo", "fecha_registro")
    list_filter = ("aprobado_operativo",)
