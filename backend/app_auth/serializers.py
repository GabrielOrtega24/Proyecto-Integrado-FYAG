"""
Serializers de autenticación JWT (sin selector manual de rol) y perfil de usuario.
Cumple la observación EV2 del docente: el enrutamiento depende exclusivamente
del rol asignado en PostgreSQL y embebido en el token JWT.
"""

from datetime import timedelta
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Rol, Usuario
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


class RolSerializer(serializers.ModelSerializer):
    """Catálogo de roles RBAC para poblar la administración de usuarios (CU-02)."""

    class Meta:
        model = Rol
        fields = ("id_rol", "nombre_rol", "descripcion", "permisos_rbac_json", "nivel_acceso")


class UsuarioAdminSerializer(serializers.ModelSerializer):
    """Lectura de usuarios para el Administrador General (sin exponer el hash)."""

    rol = serializers.CharField(source="rol.nombre_rol", read_only=True)
    rol_id = serializers.IntegerField(read_only=True)
    bloqueado = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = (
            "id_usuario",
            "rut",
            "nombre_completo",
            "email",
            "rol",
            "rol_id",
            "activo",
            "bloqueado",
            "intentos_fallidos",
            "creado_en",
            "last_login",
        )

    def get_bloqueado(self, obj) -> bool:
        return obj.esta_bloqueado()


class UsuarioCreacionSerializer(serializers.ModelSerializer):
    """
    Alta de usuario (CU-02 / RNF-05): valida RUT Módulo 11, unicidad de RUT/email,
    password contra AUTH_PASSWORD_VALIDATORS y rol contra los 6 perfiles seedeados.
    """

    rol = serializers.SlugRelatedField(
        slug_field="nombre_rol", queryset=Rol.objects.filter(activo=True)
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = Usuario
        fields = ("id_usuario", "rut", "email", "nombre_completo", "rol", "password")
        read_only_fields = ("id_usuario",)

    def validate_rut(self, valor):
        rut = validar_rut_chileno(valor)
        if Usuario.objects.filter(rut=rut).exists():
            raise serializers.ValidationError("Ya existe un usuario con este RUT.")
        return rut

    def validate_email(self, valor):
        if Usuario.objects.filter(email__iexact=valor).exists():
            raise serializers.ValidationError("Ya existe un usuario con este correo.")
        return valor

    def validate(self, attrs):
        try:
            validate_password(attrs.get("password"))
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)}) from error
        return attrs

    def create(self, validated_data):
        return Usuario.objects.create_user(**validated_data)


class UsuarioActualizacionSerializer(serializers.ModelSerializer):
    """Edición e inactivación lógica (activo=False) de usuarios (CU-02)."""

    rol = serializers.SlugRelatedField(
        slug_field="nombre_rol",
        queryset=Rol.objects.filter(activo=True),
        required=False,
    )
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = Usuario
        fields = ("email", "nombre_completo", "rol", "activo", "password")

    def validate_email(self, valor):
        duplicados = Usuario.objects.filter(email__iexact=valor).exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise serializers.ValidationError("Ya existe un usuario con este correo.")
        return valor

    def validate(self, attrs):
        request = self.context.get("request")
        if request is not None and self.instance == request.user:
            if attrs.get("activo") is False:
                raise serializers.ValidationError("No puede desactivar su propia cuenta.")
            nuevo_rol = attrs.get("rol")
            if nuevo_rol is not None and nuevo_rol.nombre_rol != ROL_ADMIN_GENERAL:
                raise serializers.ValidationError(
                    "No puede quitarse a sí mismo el rol de Administrador General."
                )
        password = attrs.get("password")
        if password:
            try:
                validate_password(password, user=self.instance)
            except DjangoValidationError as error:
                raise serializers.ValidationError({"password": list(error.messages)}) from error
        return attrs

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
