from django.db import models


class PagoRegistrado(models.Model):
    """Proyección de lectura de los movimientos de caja del esquema de FYAG."""

    id_pago = models.AutoField(primary_key=True)
    tipo_flujo = models.CharField(max_length=20)
    monto_pagado = models.DecimalField(max_digits=14, decimal_places=2)
    fecha_pago = models.DateField()

    class Meta:
        db_table = "pagos"
        # Proyección de solo lectura: la tabla la define y crea `app_presupuestos.Pago`.
        managed = False
