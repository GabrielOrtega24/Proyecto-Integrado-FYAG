"""Modelo ORM de Obras con los 8 tipos de servicio y 4 estados oficiales (Anexo C)."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone


class Obra(models.Model):
    TIPOS_SERVICIO = [
        ("PROYECTO", "Proyecto"),
        ("MANTENCION", "Mantención"),
        ("CLIMATIZACION", "Climatización"),
        ("ELECTRICO", "Proyecto eléctrico"),
        ("EMERGENCIA", "Emergencia"),
        ("GARANTIA", "Garantía"),
        ("REPUESTOS", "Venta de repuestos"),
        ("MEJORAS", "Mejoras"),
    ]

    ESTADOS_OBRA = [
        ("EN_PROCESO", "En proceso"),
        ("FINALIZADA", "Finalizada"),
        ("SUSPENDIDA", "Suspendida"),
        ("CANCELADA", "Cancelada"),
    ]

    id_obra = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        "app_maestros.Cliente", on_delete=models.RESTRICT, db_column="id_cliente", related_name="obras"
    )
    id_presupuesto = models.IntegerField(null=True, blank=True)
    supervisor = models.ForeignKey(
        "app_auth.Usuario", on_delete=models.RESTRICT, db_column="id_supervisor", related_name="obras_supervisadas"
    )
    tecnico_responsable = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_tecnico_responsable",
        null=True,
        blank=True,
        related_name="obras_asignadas",
    )
    codigo_obra = models.CharField(max_length=30, unique=True)
    nombre_proyecto = models.CharField(max_length=150)
    ubicacion_planta = models.CharField(max_length=200)
    tipo_servicio = models.CharField(max_length=30, choices=TIPOS_SERVICIO)
    estado_actual = models.CharField(max_length=20, choices=ESTADOS_OBRA, default="EN_PROCESO")
    fecha_creacion = models.DateField(default=timezone.localdate)
    # Planificación: nullable a propósito, las obras históricas no las tienen.
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_estimada_termino = models.DateField(null=True, blank=True)
    presupuesto_asignado = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    costo_acumulado_real = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    horas_hombre_totales = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "obras"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return f"{self.codigo_obra} - {self.nombre_proyecto}"


class HistorialEstadoObra(models.Model):
    id_historial_estado = models.AutoField(primary_key=True)
    obra = models.ForeignKey(Obra, on_delete=models.RESTRICT, db_column="id_obra")
    usuario = models.ForeignKey("app_auth.Usuario", on_delete=models.RESTRICT, db_column="id_usuario")
    estado_anterior = models.CharField(max_length=20, choices=Obra.ESTADOS_OBRA, null=True, blank=True)
    estado_nuevo = models.CharField(max_length=20, choices=Obra.ESTADOS_OBRA)
    justificacion_cambio = models.TextField()
    fecha_transicion = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "historial_estados_obra"
        managed = getattr(settings, "TESTING", False)
