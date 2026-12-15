from django.contrib import admin

from .models import Pago


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    """Abonos en modo solo lectura.

    Los pagos deben registrarse por la API de finanzas para que se valide el
    saldo, se actualice `estado_pago` y quede el evento en la bitácora. El admin
    no permite alta, edición ni borrado (RN-01, RN-06, CU-10).
    """

    list_display = ("id_pago", "tipo_flujo", "monto_pagado", "fecha_pago", "medio_pago")
    list_filter = ("tipo_flujo", "medio_pago")
    search_fields = ("comprobante_ref",)
    readonly_fields = (
        "id_pago",
        "id_documento_compra",
        "obra",
        "usuario_registro",
        "tipo_flujo",
        "monto_pagado",
        "fecha_pago",
        "medio_pago",
        "comprobante_ref",
        "observaciones",
        "idempotency_key",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
