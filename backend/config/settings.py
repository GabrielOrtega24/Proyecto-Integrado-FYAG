"""
Configuración Django 5.1.3 — Proyecto [Omega] FYAG (LOMT).
Conectado a PostgreSQL 16 (Neon Cloud) vía DATABASE_URL, con JWT (15 min / 8 h),
hashing Argon2id, CORS para frontend React/PWA y manejador seguro de errores (OWASP A05).
"""

import os
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

TESTING = "test" in sys.argv or "pytest" in sys.modules

# Seguridad base desde variables de entorno
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "clave-temporal-solo-desarrollo-fyag")
DEBUG = os.getenv("DEBUG", "False").strip().lower() in ("true", "1", "yes")
FYAG_PRESENTATION_ENABLED = os.getenv("FYAG_PRESENTATION_ENABLED", "").strip() == "1"

_raw_hosts = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,.onrender.com")
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Librerías externas
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Apps de dominio Proyecto [Omega]
    "app_auth",
    "app_maestros",
    "app_compras",
    "app_cardex",
    "app_obras",
    "app_presupuestos",
    "app_terreno",
    "app_auditoria",
    "app_reportes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de Datos: Neon PostgreSQL 16 vía DATABASE_URL (fallback SQLite solo en tests/local sin URL)
def _build_database_config() -> dict:
    db_url = os.getenv("DATABASE_URL", "").strip()
    if db_url and not TESTING:
        parsed = urlparse(db_url)
        query_params = parse_qs(parsed.query)
        sslmode = query_params.get("sslmode", ["require"])[0]
        return {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": parsed.path.lstrip("/"),
                "USER": parsed.username or "",
                "PASSWORD": parsed.password or "",
                "HOST": parsed.hostname or "",
                "PORT": str(parsed.port or 5432),
                "CONN_MAX_AGE": 600,
                "OPTIONS": {"sslmode": sslmode},
            }
        }
    return {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "TEST": {"MIGRATE": False},
        }
    }


DATABASES = _build_database_config()

# Modelo de usuario personalizado alineado a la tabla PostgreSQL `usuarios`
AUTH_USER_MODEL = "app_auth.Usuario"

# Hashing criptográfico prioritario Argon2id (OWASP A02 / RNF-05)
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Django REST Framework + Autenticación Stateless JWT + Prohibición global de DELETE (RN-01)
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
        "app_auth.permissions.ProhibirBorradoFisicoPermission",
    ),
    "EXCEPTION_HANDLER": "app_auth.exceptions.manejador_seguro_excepciones_fyag",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

# Políticas JWT: Access 15 minutos, Refresh 8 horas con rotación y blacklist (RNF-05)
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "USER_ID_FIELD": "id_usuario",
    "USER_ID_CLAIM": "user_id",
    "ALGORITHM": "HS256",
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# CORS para Frontend React Web + PWA (Vercel / localhost)
_raw_cors = os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
CORS_ALLOWED_ORIGINS = [o.strip() for o in _raw_cors.split(",") if o.strip()]
CORS_ALLOW_CREDENTIALS = True

# Correo saliente (CU-12: despacho del comprobante de hoja de servicio firmada).
# En desarrollo escribe en consola; en producción usa SMTP para no volcar el PDF
# firmado (RUT y firma del cliente) en los logs. Se configura por entorno.
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND") or (
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG or TESTING
    else "django.core.mail.backends.smtp.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@fyag.cl")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
try:
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
except ValueError:
    EMAIL_PORT = 587
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").lower() in ("1", "true", "yes")
EMAIL_TIMEOUT = 15


# Almacenamiento de evidencias. El modo local también admite un volumen persistente.
MEDIA_ROOT = os.getenv("EVIDENCIAS_MEDIA_ROOT", "")
EVIDENCIAS_S3_BUCKET = os.getenv("EVIDENCIAS_S3_BUCKET", "").strip()
if EVIDENCIAS_S3_BUCKET:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": EVIDENCIAS_S3_BUCKET,
                "endpoint_url": os.getenv("EVIDENCIAS_S3_ENDPOINT") or None,
                "region_name": os.getenv("AWS_REGION") or None,
                "default_acl": None,
                "querystring_auth": True,
                "file_overwrite": False,
            },
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


# Cabeceras de seguridad en producción (HTTPS / TLS 1.3 en Render)
if not DEBUG and not TESTING:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Localización Chile
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# Archivos estáticos (WhiteNoise para Render)
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
