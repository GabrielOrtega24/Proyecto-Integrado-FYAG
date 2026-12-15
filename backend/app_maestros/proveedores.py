"""Mantención de proveedores para Administración y Finanzas."""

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

from .models import Proveedor


def proveedores_con_rut_compacto(queryset):
    valor = Replace(Replace(Replace("rut", Value("."), Value("")), Value("-"), Value("")), Value(" "), Value(""))
    return queryset.alias(rut_compacto=Upper(valor))


class ProveedorResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proveedor
        fields = ("id_proveedor", "rut", "razon_social", "giro", "comuna", "ciudad", "activo")


class ProveedorFichaSerializer(serializers.ModelSerializer):
    rut = serializers.CharField(max_length=12)
    plazo_credito_dias = serializers.IntegerField(min_value=0, max_value=32767, required=False)

    class Meta:
        model = Proveedor
        fields = (
            "id_proveedor", "rut", "razon_social", "giro", "direccion", "region",
            "comuna", "ciudad", "telefono", "banco", "tipo_cuenta", "numero_cuenta",
            "email_pagos", "plazo_credito_dias", "activo", "creado_en",
        )
        read_only_fields = ("creado_en",)

    def validate_rut(self, valor):
        if not re.fullmatch(r"(?:[0-9]{7,8}|[0-9]{1,2}(?:\.[0-9]{3}){2})-?[0-9Kk]", valor):
            raise serializers.ValidationError("Introduce un RUT chileno válido.")
        rut = validar_rut_chileno(valor)
        cuerpo, verificador = rut.split("-")
        cuerpo = cuerpo.lstrip("0")
        rut = validar_rut_chileno(f"{cuerpo}-{verificador}")
        compacto = cuerpo + verificador
        duplicados = proveedores_con_rut_compacto(Proveedor.objects.all()).filter(
            rut_compacto__in=(compacto, compacto.zfill(9)),
        )
        if self.instance is not None:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise serializers.ValidationError("Ya existe un proveedor con este RUT.")
        return rut


def guardar_proveedor(serializer):
    try:
        with transaction.atomic():
            return serializer.save()
    except IntegrityError as error:
        diagnostico = getattr(error.__cause__, "diag", None)
        if (
            getattr(diagnostico, "constraint_name", None) == "proveedores_rut_key"
            or "UNIQUE constraint failed: proveedores.rut" in str(error)
        ):
            raise serializers.ValidationError({"rut": "Ya existe un proveedor con este RUT."}) from error
        raise


class ProveedorBaseView:
    queryset = Proveedor.objects.order_by("razon_social", "id_proveedor")
    serializer_class = ProveedorFichaSerializer
    permission_classes = (ProhibirBorradoFisicoPermission, RBACPorRolPermission)
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def auditar(self, proveedor, accion, *, campos, activo_anterior=None):
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada="proveedores",
            id_registro_afectado=proveedor.pk,
            accion=accion,
            motivo="Mantención de proveedores",
            valor_anterior={"activo": activo_anterior} if activo_anterior is not None else None,
            valor_nuevo={"activo": proveedor.activo, "campos": campos},
            ip_origen=self.request.META.get("REMOTE_ADDR"),
        )


class ProveedorListaView(ProveedorBaseView, generics.ListCreateAPIView):
    def get_serializer_class(self):
        if self.request.method == "GET":
            return ProveedorResumenSerializer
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
                queryset = proveedores_con_rut_compacto(queryset)
                filtro |= Q(rut_compacto__contains=rut)
            queryset = queryset.filter(filtro)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        proveedor = guardar_proveedor(serializer)
        self.auditar(proveedor, "CREAR_PROVEEDOR", campos=list(serializer.validated_data))


class ProveedorFichaView(ProveedorBaseView, generics.RetrieveUpdateAPIView):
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
        proveedor = guardar_proveedor(serializer)
        self.auditar(
            proveedor, "EDITAR_PROVEEDOR", campos=campos, activo_anterior=activo_anterior,
        )


urlpatterns = [
    path("proveedores/", ProveedorListaView.as_view(), name="maestros-proveedores"),
    path("proveedores/<int:pk>/", ProveedorFichaView.as_view(), name="maestros-proveedor"),
]
