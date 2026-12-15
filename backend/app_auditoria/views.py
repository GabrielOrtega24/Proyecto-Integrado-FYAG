"""Endpoint de consulta de Bitácora Forense (solo Administrador General y Perfil Consulta)."""

from rest_framework import generics
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
)
from .models import BitacoraAuditoria
from .serializers import BitacoraAuditoriaSerializer


class BitacoraListView(generics.ListAPIView):
    """GET /api/v1/auditoria/bitacora/ — Lectura inmutable con filtro por entidad o acción."""

    serializer_class = BitacoraAuditoriaSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_CONSULTA)

    def get_queryset(self):
        qs = BitacoraAuditoria.objects.select_related("usuario").all()
        entidad = self.request.query_params.get("entidad")
        accion = self.request.query_params.get("accion")
        id_registro = self.request.query_params.get("id_registro_afectado")
        if entidad:
            qs = qs.filter(entidad_afectada__iexact=entidad)
        if accion:
            qs = qs.filter(accion__iexact=accion)
        if id_registro:
            # Trazabilidad de un registro puntual (por ejemplo, una obra en la ficha).
            qs = qs.filter(id_registro_afectado=id_registro)
        return qs
