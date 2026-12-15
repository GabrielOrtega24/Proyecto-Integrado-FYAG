"""Servicio transversal para registrar eventos forenses INSERT-ONLY en `bitacora_auditoria`."""

from typing import Any, Optional
from .models import BitacoraAuditoria


def registrar_bitacora_inmutable(
    *,
    usuario,
    entidad_afectada: str,
    id_registro_afectado: Any,
    accion: str,
    motivo: str,
    valor_anterior: Optional[dict] = None,
    valor_nuevo: Optional[dict] = None,
    ip_origen: Optional[str] = None,
) -> BitacoraAuditoria:
    """
    Inserta un registro inmutable en `bitacora_auditoria` (RN-06 / Ley N° 21.459).
    Llamar desde cualquier servicio de Compras, Cardex, Obras o Seguridad.
    """
    return BitacoraAuditoria.objects.create(
        usuario=usuario if getattr(usuario, "is_authenticated", False) else None,
        entidad_afectada=entidad_afectada,
        id_registro_afectado=str(id_registro_afectado),
        accion=accion,
        valor_anterior_json=valor_anterior,
        valor_nuevo_json=valor_nuevo or {},
        motivo=motivo,
        ip_origen=ip_origen,
    )
