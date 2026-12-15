"""
Modelos ORM de autenticación y roles RBAC mapeados directamente a las tablas
`roles` y `usuarios` de PostgreSQL 16 (`database/01_schema_ddl.sql`).
"""

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Rol(models.Model):
    id_rol = models.AutoField(primary_key=True)
    nombre_rol = models.CharField(max_length=50, unique=True)
    descripcion = models.CharField(max_length=200, blank=True, null=True)
    permisos_rbac_json = models.JSONField(default=dict)
    nivel_acceso = models.SmallIntegerField(default=1)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "roles"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return self.nombre_rol


class UsuarioManager(BaseUserManager):
    def create_user(self, rut: str, email: str, nombre_completo: str, rol: Rol, password: str = None, **extra_fields):
        if not rut:
            raise ValueError("El usuario debe tener un RUT válido.")
        if not email:
            raise ValueError("El usuario debe tener un correo electrónico.")
        email = self.normalize_email(email)
        user = self.model(
            rut=rut,
            email=email,
            nombre_completo=nombre_completo,
            rol=rol,
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, rut: str, email: str, nombre_completo: str, password: str = None, **extra_fields):
        rol_admin, _ = Rol.objects.get_or_create(
            nombre_rol="Administrador General",
            defaults={"nivel_acceso": 10, "permisos_rbac_json": {"dashboard": True, "delete_fisico": False}},
        )
        return self.create_user(
            rut=rut,
            email=email,
            nombre_completo=nombre_completo,
            rol=rol_admin,
            password=password,
            **extra_fields,
        )


class Usuario(AbstractBaseUser):
    id_usuario = models.AutoField(primary_key=True)
    rol = models.ForeignKey(Rol, on_delete=models.RESTRICT, db_column="id_rol", related_name="usuarios")
    rut = models.CharField(max_length=12, unique=True)
    email = models.EmailField(max_length=120, unique=True)
    nombre_completo = models.CharField(max_length=150)
    password = models.CharField(max_length=255, db_column="password_hash")
    intentos_fallidos = models.SmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(blank=True, null=True)
    last_login = models.DateTimeField(blank=True, null=True, db_column="ultimo_acceso")
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(default=timezone.now)

    objects = UsuarioManager()

    USERNAME_FIELD = "rut"
    REQUIRED_FIELDS = ["email", "nombre_completo"]

    class Meta:
        db_table = "usuarios"
        managed = getattr(settings, "TESTING", False)

    @property
    def is_active(self) -> bool:
        return self.activo

    @property
    def is_staff(self) -> bool:
        return self.rol.nombre_rol == "Administrador General"

    @property
    def is_superuser(self) -> bool:
        return self.rol.nombre_rol == "Administrador General"

    def has_perm(self, perm, obj=None) -> bool:
        return self.is_superuser

    def has_module_perms(self, app_label) -> bool:
        return self.is_superuser

    def esta_bloqueado(self) -> bool:
        return bool(self.bloqueado_hasta and self.bloqueado_hasta > timezone.now())

    def __str__(self) -> str:
        return f"{self.nombre_completo} ({self.rut})"
