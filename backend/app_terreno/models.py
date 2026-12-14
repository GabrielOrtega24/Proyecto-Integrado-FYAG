"""
Modelos ORM de Operación en Terreno (PWA) mapeados a PostgreSQL 16 (`01_schema_ddl.sql`):
`hojas_servicio`, `consumos_material`, `evidencias` y `checklists` (JSONB).
"""

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class HojaServicio(models.Model):
    id_hoja_servicio = models.AutoField(primary_key=True)
    obra = models.ForeignKey(
        "app_obras.Obra",
        on_delete=models.RESTRICT,
        db_column="id_obra",
        related_name="hojas_servicio",
    )
    tecnico = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_tecnico",
        related_name="hojas_servicio",
    )
    uuid_offline_pwa = models.UUIDField(unique=True, default=uuid.uuid4)
    fecha_inicio = models.DateTimeField(default=timezone.now)
    fecha_termino = models.DateTimeField(null=True, blank=True)
    horas_hombre_registradas = models.DecimalField(
        max_digits=6, decimal_places=2, default=Decimal("0.00")
    )
    gps_latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    gps_longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    sincronizado_offline = models.BooleanField(default=False)
    observaciones = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "hojas_servicio"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-fecha_inicio", "-id_hoja_servicio"]

    def __str__(self) -> str:
        return f"Hoja #{self.pk} ({self.obra.codigo_obra})"


class ConsumoMaterial(models.Model):
    ESTADOS_DISCREPANCIA = [
        ("PENDIENTE", "Pendiente de revisión"),
        ("REGULARIZADA", "Consumo regularizado"),
        ("RECHAZADA", "Discrepancia rechazada"),
    ]

    id_consumo = models.AutoField(primary_key=True)
    hoja_servicio = models.ForeignKey(
        HojaServicio,
        on_delete=models.RESTRICT,
        db_column="id_hoja_servicio",
        related_name="consumos",
    )
    articulo = models.ForeignKey(
        "app_maestros.Articulo",
        on_delete=models.RESTRICT,
        db_column="id_articulo",
        related_name="consumos_terreno",
    )
    cantidad_utilizada = models.DecimalField(max_digits=12, decimal_places=2)
    alerta_discrepancia_stock = models.BooleanField(default=False)
    observacion_discrepancia = models.CharField(max_length=200, null=True, blank=True)
    # RN-19: la discrepancia no se cierra sola; Bodega decide si el consumo
    # existió (y se registra) o si el reporte era incorrecto (se rechaza).
    estado_discrepancia = models.CharField(
        max_length=20, choices=ESTADOS_DISCREPANCIA, null=True, blank=True, default=None
    )
    movimiento_resolucion = models.OneToOneField(
        "app_cardex.MovimientoCardex",
        on_delete=models.RESTRICT,
        db_column="id_movimiento_resolucion",
        null=True,
        blank=True,
        related_name="consumo_regularizado",
    )
    usuario_resolucion = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_resolucion",
        null=True,
        blank=True,
        related_name="discrepancias_resueltas",
    )
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    motivo_resolucion = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = "consumos_material"
        managed = getattr(settings, "TESTING", False)


class Evidencia(models.Model):
    TIPOS_EVIDENCIA = [
        ("FOTO_WEBP", "Fotografía WebP"),
        ("FIRMA_PNG", "Firma digital PNG"),
        ("PDF_COMPROBANTE", "Comprobante PDF"),
    ]

    id_evidencia = models.AutoField(primary_key=True)
    hoja_servicio = models.ForeignKey(
        HojaServicio,
        on_delete=models.RESTRICT,
        db_column="id_hoja_servicio",
        related_name="evidencias",
    )
    tipo_evidencia = models.CharField(max_length=25, choices=TIPOS_EVIDENCIA)
    s3_object_key_uri = models.CharField(max_length=255)
    hash_sha256_integridad = models.CharField(max_length=64)
    peso_kb = models.IntegerField()
    firmante_nombre = models.CharField(max_length=120, null=True, blank=True)
    firmante_rut = models.CharField(max_length=12, null=True, blank=True)
    fecha_subida = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "evidencias"
        managed = getattr(settings, "TESTING", False)


class Checklist(models.Model):
    id_checklist = models.AutoField(primary_key=True)
    hoja_servicio = models.ForeignKey(
        HojaServicio,
        on_delete=models.RESTRICT,
        db_column="id_hoja_servicio",
        related_name="checklists",
    )
    tipo_equipo_frigorifico = models.CharField(max_length=80)
    respuestas_botones_json = models.JSONField(default=dict)
    aprobado_operativo = models.BooleanField(default=False)
    fecha_registro = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "checklists"
        managed = getattr(settings, "TESTING", False)


class RequerimientoTerreno(models.Model):
    """Levantamiento de una necesidad detectada en terreno (CU-11 → CU-10).

    El técnico registra lo que el cliente necesita; Administración o Finanzas
    decide si se convierte en cotización (`presupuestos`) o se rechaza con motivo.
    """

    ESTADOS = [
        ("PENDIENTE", "Pendiente de revisión"),
        ("COTIZADO", "Convertido en cotización"),
        ("RECHAZADO", "Rechazado"),
    ]

    PRIORIDADES = [
        ("BAJA", "Baja"),
        ("MEDIA", "Media"),
        ("ALTA", "Alta"),
    ]

    id_requerimiento = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        "app_maestros.Cliente",
        on_delete=models.RESTRICT,
        db_column="id_cliente",
        related_name="requerimientos_terreno",
    )
    obra = models.ForeignKey(
        "app_obras.Obra",
        on_delete=models.RESTRICT,
        db_column="id_obra",
        null=True,
        blank=True,
        related_name="requerimientos_terreno",
    )
    solicitante = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_solicitante",
        related_name="requerimientos_levantados",
    )
    titulo = models.CharField(max_length=120)
    descripcion = models.TextField()
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, default="MEDIA")
    monto_estimado = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default="PENDIENTE")
    presupuesto = models.OneToOneField(
        "app_presupuestos.Presupuesto",
        on_delete=models.RESTRICT,
        db_column="id_presupuesto",
        null=True,
        blank=True,
        related_name="requerimiento_origen",
    )
    usuario_resolucion = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario_resolucion",
        null=True,
        blank=True,
        related_name="requerimientos_resueltos",
    )
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    motivo_resolucion = models.CharField(max_length=200, null=True, blank=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "requerimientos_terreno"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-creado_en", "-id_requerimiento"]

    def __str__(self) -> str:
        return f"REQ-{self.pk} - {self.titulo}"
