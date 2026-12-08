from django.contrib import admin

from .models import Pago


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ("id_pago", "tipo_flujo", "monto_pagado", "fecha_pago", "medio_pago")
    list_filter = ("tipo_flujo", "medio_pago")
    search_fields = ("comprobante_ref",)
