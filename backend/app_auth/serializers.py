"""
Serializers de autenticación JWT (sin selector manual de rol) y perfil de usuario.
Cumple la observación EV2 del docente: el enrutamiento depende exclusivamente
del rol asignado en PostgreSQL y embebido en el token JWT.
"""

from datetime import timedelta
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Usuario
from .permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from .validators import validar_rut_chileno

RUTAS_POR_ROL = {
    ROL_ADMIN_GENERAL: "/dashboard",
    ROL_FINANZAS: "/finanzas",
    ROL_BODEGA: "/bodega",
    ROL_SUPERVISOR: "/obras",
    ROL_TECNICO: "/pwa/mis-obras",
    ROL_CONSULTA: "/auditoria",
}

MAX_INTENTOS_FALLIDOS = 5
MINUTOS_BLOQUEO = 15


class LoginJWTSerializer(serializers.Serializer):
    """Recibe únicamente RUT y contraseña; valida Módulo 11 y bloquea fuerza bruta."""

    rut = serializers.CharField(max_length=15)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        rut_normalizado = validar_rut_chileno(attrs.get("rut", ""))
        password = attrs.get("password", "")

        try:
            usuario = Usuario.objects.select_related("rol").get(rut=rut_normalizado)
        except Usuario.DoesNotExist:
            raise serializers.ValidationError("Credenciales inválidas.")

        if not usuario.activo:
            raise serializers.ValidationError("Cuenta desactivada. Contacte al Administrador General.")

        if usuario.esta_bloqueado():
            raise serializers.ValidationError(
                "Cuenta bloqueada temporalmente por 15 minutos tras múltiples intentos fallidos."
            )

        if not usuario.check_password(password):
            usuario.intentos_fallidos += 1
            if usuario.intentos_fallidos >= MAX_INTENTOS_FALLIDOS:
                usuario.bloqueado_hasta = timezone.now() + timedelta(minutes=MINUTOS_BLOQUEO)
            usuario.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
            raise serializers.ValidationError("Credenciales inválidas.")

        # Login exitoso: reinicia contadores y genera tokens JWT con claims de rol
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        usuario.last_login = timezone.now()
        usuario.save(update_fields=["intentos_fallidos", "bloqueado_hasta", "last_login"])

        refresh = RefreshToken.for_user(usuario)
        refresh["rut"] = usuario.rut
        refresh["rol"] = usuario.rol.nombre_rol
        refresh["nivel_acceso"] = usuario.rol.nivel_acceso
        refresh["nombre_completo"] = usuario.nombre_completo

        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "usuario": {
                "id_usuario": usuario.id_usuario,
                "rut": usuario.rut,
                "nombre_completo": usuario.nombre_completo,
                "email": usuario.email,
                "rol": usuario.rol.nombre_rol,
                "nivel_acceso": usuario.rol.nivel_acceso,
                "permisos": usuario.rol.permisos_rbac_json,
                "ruta_destino": RUTAS_POR_ROL.get(usuario.rol.nombre_rol, "/"),
            },
        }


class UsuarioPerfilSerializer(serializers.ModelSerializer):
    rol = serializers.CharField(source="rol.nombre_rol", read_only=True)
    nivel_acceso = serializers.IntegerField(source="rol.nivel_acceso", read_only=True)
    permisos = serializers.JSONField(source="rol.permisos_rbac_json", read_only=True)
    ruta_destino = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = [
            "id_usuario",
            "rut",
            "nombre_completo",
            "email",
            "rol",
            "nivel_acceso",
            "permisos",
            "ruta_destino",
        ]

    def get_ruta_destino(self, obj) -> str:
        return RUTAS_POR_ROL.get(obj.rol.nombre_rol, "/")
