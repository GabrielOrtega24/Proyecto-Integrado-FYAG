"""Mantención de clientes para Administración y Finanzas (CU-03, RF-01 / RN-05).

Espejo del módulo de proveedores: RUT de la empresa validado por Módulo 11 y
único (comparado en forma compacta), RUT del representante legal validado por
Módulo 11 pero no único, inactivación lógica y bitácora inmutable. Sin borrado
físico (RN-05).
"""

import re

from django.db import IntegrityError, transaction
from django.db.models import Q, Value
from django.db.models.functions import Replace, Upper
from django.urls import path
from rest_framework import generics, serializers

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
)
from app_auth.validators import validar_rut_chileno

from .models import Cliente

PATRON_RUT = r"(?:[0-9]{7,8}|[0-9]{1,2}(?:\.[0-9]{3}){2})-?[0-9Kk]"


def clientes_con_rut_compacto(queryset):
    valor = Replace(Replace(Replace("rut", Value("."), Value("")), Value("-"), Value("")), Value(" "), Value(""))
    return queryset.alias(rut_compacto=Upper(valor))


def normalizar_rut(valor):
    """Valida Módulo 11 y devuelve la forma canónica `cuerpo-dv` sin ceros a la izquierda."""
    if not re.fullmatch(PATRON_RUT, valor):
        raise serializers.ValidationError("Introduce un RUT chileno válido.")
    rut = validar_rut_chileno(valor)
    cuerpo, verificador = rut.split("-")
    cuerpo = cuerpo.lstrip("0") or "0"
    return validar_rut_chileno(f"{cuerpo}-{verificador}")


class ClienteResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = ("id_cliente", "rut", "razon_social", "giro", "comuna", "ciudad", "activo")


class ClienteFichaSerializer(serializers.ModelSerializer):
    rut = serializers.CharField(max_length=12)
    representante_legal_rut = serializers.CharField(max_length=12)

    class Meta:
        model = Cliente
        fields = (
            "id_cliente", "rut", "razon_social", "giro", "direccion", "region",
            "comuna", "ciudad", "representante_legal_nombre", "representante_legal_rut",
            "activo", "creado_en",
        )
        read_only_fields = ("creado_en",)

    def validate_rut(self, valor):
        rut = normalizar_rut(valor)
        cuerpo, verificador = rut.split("-")
        compacto = cuerpo + verificador
        duplicados = clientes_con_rut_compacto(Cliente.objects.all()).filter(
            rut_compacto__in=(compacto, compacto.zfill(9)),
        )
        if self.instance is not None:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise serializers.ValidationError("Ya existe un cliente con este RUT.")
        return rut

    def validate_representante_legal_rut(self, valor):
        return normalizar_rut(valor)


def guardar_cliente(serializer):
    try:
        with transaction.atomic():
            return serializer.save()
    except IntegrityError as error:
        diagnostico = getattr(error.__cause__, "diag", None)
        if (
            getattr(diagnostico, "constraint_name", None) == "clientes_rut_key"
            or "UNIQUE constraint failed: clientes.rut" in str(error)
        ):
            raise serializers.ValidationError({"rut": "Ya existe un cliente con este RUT."}) from error
        raise


class ClienteBaseView:
    queryset = Cliente.objects.order_by("razon_social", "id_cliente")
    serializer_class = ClienteFichaSerializer
    permission_classes = (ProhibirBorradoFisicoPermission, RBACPorRolPermission)
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def auditar(self, cliente, accion, *, campos, activo_anterior=None):
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada="clientes",
            id_registro_afectado=cliente.pk,
            accion=accion,
            motivo="Mantención de clientes",
            valor_anterior={"activo": activo_anterior} if activo_anterior is not None else None,
            valor_nuevo={"activo": cliente.activo, "campos": campos},
            ip_origen=self.request.META.get("REMOTE_ADDR"),
        )


class ClienteListaView(ClienteBaseView, generics.ListCreateAPIView):
    def get_serializer_class(self):
        if self.request.method == "GET":
            return ClienteResumenSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = super().get_queryset()
        activo = self.request.query_params.get("activo")
        if activo is not None:
            try:
                queryset = queryset.filter(activo=serializers.BooleanField().run_validation(activo))
            except serializers.ValidationError as error:
                raise serializers.ValidationError({"activo": error.detail}) from error

        busqueda = self.request.query_params.get("search", "").strip()
        if busqueda:
            filtro = Q(razon_social__icontains=busqueda)
            rut = busqueda.replace(".", "").replace("-", "").replace(" ", "").upper()
            if re.fullmatch(r"[0-9]+[0-9K]?", rut):
                queryset = clientes_con_rut_compacto(queryset)
                filtro |= Q(rut_compacto__contains=rut)
            queryset = queryset.filter(filtro)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        cliente = guardar_cliente(serializer)
        self.auditar(cliente, "CREAR_CLIENTE", campos=list(serializer.validated_data))


class ClienteFichaView(ClienteBaseView, generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        return queryset.select_for_update() if self.request.method == "PATCH" else queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        anterior = serializer.instance
        activo_anterior = anterior.activo
        campos = [
            campo for campo, valor in serializer.validated_data.items()
            if getattr(anterior, campo) != valor
        ]
        if not campos:
            return
        cliente = guardar_cliente(serializer)
        self.auditar(
            cliente, "EDITAR_CLIENTE", campos=campos, activo_anterior=activo_anterior,
        )


urlpatterns = [
    path("clientes/", ClienteListaView.as_view(), name="maestros-clientes"),
    path("clientes/<int:pk>/", ClienteFichaView.as_view(), name="maestros-cliente"),
]
