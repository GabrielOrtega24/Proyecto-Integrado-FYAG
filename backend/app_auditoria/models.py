"""Modelo ORM de Bitácora Inmutable de Auditoría (`bitacora_auditoria` — RN-06, RNF-04)."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class BitacoraAuditoria(models.Model):
    id_bitacora = models.BigAutoField(primary_key=True)
    usuario = models.ForeignKey(
        "app_auth.Usuario",
        on_delete=models.RESTRICT,
        db_column="id_usuario",
        null=True,
        blank=True,
        related_name="registros_bitacora",
    )
    fecha_hora = models.DateTimeField(default=timezone.now)
    entidad_afectada = models.CharField(max_length=60)
    id_registro_afectado = models.CharField(max_length=60)
    accion = models.CharField(max_length=30)
    valor_anterior_json = models.JSONField(null=True, blank=True)
    valor_nuevo_json = models.JSONField(default=dict)
    motivo = models.TextField()
    ip_origen = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "bitacora_auditoria"
        managed = getattr(settings, "TESTING", False)
        ordering = ["-fecha_hora"]

    def __str__(self) -> str:
        return f"[{self.accion}] {self.entidad_afectada}#{self.id_registro_afectado}"
