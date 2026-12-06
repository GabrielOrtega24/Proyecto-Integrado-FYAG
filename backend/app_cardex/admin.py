from django.contrib import admin

from .models import EgresoObra, MovimientoCardex, ReversaCardex


@admin.register(MovimientoCardex)
class MovimientoCardexAdmin(admin.ModelAdmin):
    list_display = (
        "id_movimiento",
        "tipo_movimiento",
        "articulo",
        "cantidad",
        "saldo_stock_resultante",
        "obra",
        "usuario",
        "fecha_hora",
    )
    list_filter = ("tipo_movimiento",)
    search_fields = ("articulo__codigo_sku", "articulo__nombre", "obra__codigo_obra")
    readonly_fields = [field.name for field in MovimientoCardex._meta.fields]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReversaCardex)
class ReversaCardexAdmin(admin.ModelAdmin):
    list_display = (
        "id_reversa",
        "movimiento_original",
        "estado_reversa",
        "usuario_solicitante",
        "admin_autorizador",
        "fecha_solicitud",
    )
    list_filter = ("estado_reversa",)


@admin.register(EgresoObra)
class EgresoObraAdmin(admin.ModelAdmin):
    list_display = (
        "id_egreso_obra",
        "obra",
        "articulo",
        "cantidad_despachada",
        "costo_imputado_pmp",
        "valor_imputado_lista",
        "fecha_despacho",
    )
