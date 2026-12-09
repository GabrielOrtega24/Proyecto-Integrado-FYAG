"""Modelos ORM de Cardex Inmutable, Reversas Autorizadas y Egresos a Obra (RN-01 a RN-03, RN-14)."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class MovimientoCardex(models.Model):
    TIPOS_MOVIMIENTO = [
        ("INGRESO", "Ingreso por compra"),
        ("EGRESO_OBRA", "Egreso a obra"),
        ("REVERSA", "Reversa autorizada"),
        ("MERMA", "Merma justificada"),
        ("DEVOLUCION_PROVEEDOR", "Devolución a proveedor"),
        ("USO_INTERNO", "Uso interno"),
        ("CAMBIO_OBRA", "Cambio de obra"),
        ("AJUSTE_INVENTARIO", "Ajuste de inventario"),
    ]

    id_movimiento = models.BigAutoField(primary_key=True)
    articulo = models.ForeignKey(
        "app_maestros.Articulo", on_delete=models.RESTRICT, db_column="id_articulo", related_name="movimientos"
    )
    usuario = models.ForeignKey(
        "app_auth.Usuario", on_delete=models.RESTRICT, db_column="id_usuario", related_name="movimientos_cardex"
    )
    id_documento_compra = models.IntegerField(null=True, blank=True)
    obra = models.ForeignKey(
        "app_obras.Obra",
        on_delete=models.RESTRICT,
        db_column="id_obra",
        null=True,
        blank=True,
        related_name="movimientos_cardex",
    )
    tipo_movimiento = models.CharField(max_length=25, choices=TIPOS_MOVIMIENTO)
    fecha_hora = models.DateTimeField(default=timezone.now)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    saldo_stock_resultante = models.DecimalField(max_digits=12, decimal_places=2)
    costo_pmp_momento = models.DecimalField(max_digits=12, decimal_places=2)
    precio_lista_momento = models.DecimalField(max_digits=12, decimal_places=2)
    destino_uso_interno = models.CharField(max_length=120, null=True, blank=True)
    observaciones = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "movimientos_cardex"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-fecha_hora"]


class ReversaCardex(models.Model):
    ESTADOS_REVERSA = [
        ("PENDIENTE", "Pendiente"),
        ("APROBADA", "Aprobada"),
        ("RECHAZADA", "Rechazada"),
    ]

    id_reversa = models.AutoField(primary_key=True)
    movimiento_original = models.ForeignKey(
        MovimientoCardex,
        on_delete=models.RESTRICT,
        db_column="id_movimiento_orig",
        related_name="reversas_solicitadas",
    )
    movimiento_compensatorio = models.OneToOneField(
        MovimientoCardex,
        on_delete=models.RESTRICT,
        db_column="id_movimiento_comp",
        null=True,
        blank=True,
        related_name="reversa_generada",
    )
    usuario_solicitante = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_solicitante",
        related_name="reversas_solicitadas",
    )
    admin_autorizador = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_admin_autorizador",
        null=True,
        blank=True,
        related_name="reversas_autorizadas",
    )
    motivo_obligatorio = models.TextField()
    estado_reversa = models.CharField(max_length=20, choices=ESTADOS_REVERSA, default="PENDIENTE")
    fecha_solicitud = models.DateTimeField(default=timezone.now)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "reversas_cardex"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-fecha_solicitud", "-id_reversa"]


class EgresoObra(models.Model):
    id_egreso_obra = models.AutoField(primary_key=True)
    obra = models.ForeignKey(
        "app_obras.Obra", on_delete=models.RESTRICT, db_column="id_obra", related_name="egresos"
    )
    movimiento = models.OneToOneField(
        MovimientoCardex, on_delete=models.RESTRICT, db_column="id_movimiento", related_name="egreso_obra"
    )
    articulo = models.ForeignKey(
        "app_maestros.Articulo", on_delete=models.RESTRICT, db_column="id_articulo", related_name="egresos_obra"
    )
    cantidad_despachada = models.DecimalField(max_digits=12, decimal_places=2)
    costo_imputado_pmp = models.DecimalField(max_digits=14, decimal_places=2)
    valor_imputado_lista = models.DecimalField(max_digits=14, decimal_places=2)
    receptor_nombre = models.CharField(max_length=120, null=True, blank=True)
    fecha_despacho = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "egresos_obra"
        managed = getattr(settings, "TESTING", False)


class InventarioFisico(models.Model):
    EN_PROCESO = "EN_PROCESO"
    FINALIZADO = "FINALIZADO"

    id_inventario = models.AutoField(primary_key=True)
    usuario_bodega = models.ForeignKey(
        "app_auth.Usuario", on_delete=models.RESTRICT, db_column="id_usuario_bodega"
    )
    fecha_apertura = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=20, default=EN_PROCESO)
    observaciones_auditoria = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "inventarios_fisicos"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-fecha_apertura", "-id_inventario"]


class DetalleInventario(models.Model):
    id_detalle_inv = models.AutoField(primary_key=True)
    inventario = models.ForeignKey(
        InventarioFisico, on_delete=models.RESTRICT, db_column="id_inventario",
        related_name="detalles",
    )
    articulo = models.ForeignKey(
        "app_maestros.Articulo", on_delete=models.RESTRICT, db_column="id_articulo",
    )
    stock_sistema_esperado = models.DecimalField(max_digits=12, decimal_places=2)
    stock_fisico_contado = models.DecimalField(max_digits=12, decimal_places=2)
    diferencia_merma = models.DecimalField(max_digits=12, decimal_places=2)
    ajuste_aplicado = models.BooleanField(default=False)
    movimiento_ajuste = models.OneToOneField(
        MovimientoCardex, db_column="id_movimiento_ajuste", null=True, blank=True,
        on_delete=models.RESTRICT,
    )

    class Meta:
        db_table = "detalles_inventario"
        managed = getattr(settings, "TESTING", False)
        ordering = ["articulo_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["inventario", "articulo"], name="uq_inventario_articulo",
            ),
        ]
