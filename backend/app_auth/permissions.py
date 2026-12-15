"""
Permisos RBAC de los 6 perfiles oficiales de FYAG y prohibición absoluta
de borrado físico (HTTP DELETE — RN-01 / OWASP A01).
"""

import logging
from rest_framework import permissions

logger_seguridad = logging.getLogger("fyag.seguridad")

# Constantes de los 6 roles oficiales (coinciden con tabla `roles` en PostgreSQL 16)
ROL_ADMIN_GENERAL = "Administrador General"
ROL_FINANZAS = "Administrativo y Finanzas"
ROL_BODEGA = "Administrador de Bodega"
ROL_SUPERVISOR = "Supervisor de Obras"
ROL_TECNICO = "Tecnico de Terreno"
ROL_CONSULTA = "Perfil Consulta"


class ProhibirBorradoFisicoPermission(permissions.BasePermission):
    """
    Regla de Negocio RN-01: Ningún perfil —ni siquiera el Administrador General—
    puede ejecutar HTTP DELETE sobre registros operativos o financieros.
    Toda corrección se realiza por reversa autorizada o inactivación lógica.
    """

    message = (
        "Política de Seguridad FYAG (RN-01): El borrado físico (HTTP DELETE) está "
        "prohibido. Utilice una solicitud de reversa autorizada o inactivación lógica."
    )

    def has_permission(self, request, view) -> bool:
        if request.method == "DELETE":
            usuario_id = getattr(request.user, "id_usuario", None)
            logger_seguridad.warning(
                "INTENTO_DELETE_BLOQUEADO | usuario_id=%s | ruta=%s",
                usuario_id,
                getattr(request, "path", "desconocida"),
            )
            return False
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "activo", False)
        )


class RBACPorRolPermission(permissions.BasePermission):
    """
    Permiso reutilizable por vista. Permite declarar en cualquier ViewSet/APIView:
        roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA)
    Además bloquea automáticamente cualquier método mutante para Perfil Consulta.
    """

    message = "No cuenta con permisos RBAC suficientes para acceder a este módulo."

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated and getattr(request.user, "activo", False)):
            return False

        rol = getattr(request.user, "rol", None)
        if rol is None or not getattr(rol, "activo", False):
            self.message = "El rol asignado al usuario está inactivo."
            return False

        rol_usuario = getattr(rol, "nombre_rol", None)
        if not rol_usuario:
            return False

        # Perfil Consulta es estrictamente solo lectura (GET, HEAD, OPTIONS)
        if rol_usuario == ROL_CONSULTA and request.method not in permissions.SAFE_METHODS:
            self.message = "El Perfil Consulta solo posee permisos de lectura (HTTP GET)."
            return False

        roles_permitidos = getattr(view, "roles_permitidos", None)
        if not roles_permitidos:
            return True
        return rol_usuario in roles_permitidos
