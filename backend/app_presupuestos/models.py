"""Modelo ORM de Presupuestos (CU-10) mapeado a la tabla `presupuestos` de PostgreSQL 16."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Presupuesto(models.Model):
    """Cabecera de presupuesto comercial (RF-07).

    El DDL define una tabla de cabecera sin líneas de detalle: el monto total se
    captura directo en `monto_estimado_neto`. La obra referencia al presupuesto
    aprobado mediante `obras.id_presupuesto` (FK lógica), por lo que aprobar un
    presupuesto NO crea una obra automáticamente.
    """

    ESTADOS = [
        ("BORRADOR", "Borrador"),
        ("PENDIENTE", "Pendiente"),
        ("APROBADO", "Aprobado"),
        ("RECHAZADO", "Rechazado"),
    ]

    id_presupuesto = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        "app_maestros.Cliente",
        on_delete=models.RESTRICT,
        db_column="id_cliente",
        related_name="presupuestos",
    )
    usuario_emisor = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_emisor",
        related_name="presupuestos_emitidos",
    )
    codigo_presupuesto = models.CharField(max_length=30, unique=True)
    fecha_emision = models.DateField(default=timezone.localdate)
    monto_estimado_neto = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    margen_esperado_pct = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default="BORRADOR")
    observaciones = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "presupuestos"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return f"{self.codigo_presupuesto} - {self.estado}"


class Pago(models.Model):
    """Abono de cuentas por cobrar (cliente) o por pagar (proveedor) — CU-10.

    `pagos` liga un cobro a una obra (`COBRO_CLIENTE`) o un pago a un documento
    de compra (`PAGO_PROVEEDOR`); el DDL exige exactamente uno de los dos orígenes.
    """

    TIPOS_FLUJO = [
        ("COBRO_CLIENTE", "Cobro a cliente"),
        ("PAGO_PROVEEDOR", "Pago a proveedor"),
    ]

    id_pago = models.AutoField(primary_key=True)
    id_documento_compra = models.IntegerField(null=True, blank=True)
    obra = models.ForeignKey(
        "app_obras.Obra",
        on_delete=models.RESTRICT,
        db_column="id_obra",
        null=True,
        blank=True,
        related_name="pagos",
    )
    usuario_registro = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_registro",
        related_name="pagos_registrados",
    )
    tipo_flujo = models.CharField(max_length=20, choices=TIPOS_FLUJO)
    monto_pagado = models.DecimalField(max_digits=14, decimal_places=2)
    fecha_pago = models.DateField(default=timezone.localdate)
    medio_pago = models.CharField(max_length=40)
    comprobante_ref = models.CharField(max_length=80, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    # Clave de idempotencia opcional: evita duplicar abonos por reintentos.
    idempotency_key = models.CharField(max_length=64, unique=True, null=True, blank=True)

    class Meta:
        db_table = "pagos"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return f"{self.tipo_flujo} {self.monto_pagado}"
