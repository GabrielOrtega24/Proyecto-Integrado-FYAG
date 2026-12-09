"""Mantención REST de contactos de clientes y proveedores (CU-03, RF-01)."""

from django.db import transaction
from django.urls import path
from rest_framework import generics, serializers

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
)

from .clientes import normalizar_rut
from .models import Cliente, Contacto, Proveedor


class ContactoSerializer(serializers.ModelSerializer):
    id_cliente = serializers.PrimaryKeyRelatedField(
        source="cliente", queryset=Cliente.objects.all(), allow_null=True, required=False,
    )
    id_proveedor = serializers.PrimaryKeyRelatedField(
        source="proveedor", queryset=Proveedor.objects.all(), allow_null=True, required=False,
    )

    class Meta:
        model = Contacto
        fields = (
            "id_contacto", "id_cliente", "id_proveedor", "tipo_contacto", "nombre_contacto",
            "rut_contacto", "cargo", "email", "telefono", "es_principal", "activo",
        )

    def validate_rut_contacto(self, valor):
        return normalizar_rut(valor) if valor else None

    def validate(self, datos):
        contacto = self.instance
        cliente = datos.get("cliente", contacto.cliente if contacto else None)
        proveedor = datos.get("proveedor", contacto.proveedor if contacto else None)
        if (cliente is None) == (proveedor is None):
            raise serializers.ValidationError(
                "Indica un cliente o un proveedor para el contacto.",
            )
        if contacto and (cliente != contacto.cliente or proveedor != contacto.proveedor):
            raise serializers.ValidationError("La entidad asociada al contacto es permanente.")

        activo = datos.get("activo", contacto.activo if contacto else True)
        principal = datos.get("es_principal", contacto.es_principal if contacto else False)
        if not activo and datos.get("es_principal"):
            raise serializers.ValidationError({"es_principal": "El contacto principal debe estar activo."})
        if not activo and principal:
            datos["es_principal"] = False
        if activo and principal:
            padre = cliente or proveedor
            type(padre).objects.select_for_update().get(pk=padre.pk)
            existentes = Contacto.objects.filter(
                cliente=cliente, proveedor=proveedor, activo=True, es_principal=True,
            )
            if contacto:
                existentes = existentes.exclude(pk=contacto.pk)
            if existentes.exists():
                raise serializers.ValidationError(
                    {"es_principal": "La entidad ya tiene un contacto principal activo."},
                )
        return datos


class FiltrosContactoSerializer(serializers.Serializer):
    id_cliente = serializers.IntegerField(min_value=1, required=False, source="cliente_id")
    id_proveedor = serializers.IntegerField(min_value=1, required=False, source="proveedor_id")
    activo = serializers.BooleanField(required=False)


class ContactoBaseView:
    queryset = Contacto.objects.select_related("cliente", "proveedor").order_by(
        "-es_principal", "nombre_contacto", "id_contacto",
    )
    serializer_class = ContactoSerializer
    permission_classes = (ProhibirBorradoFisicoPermission, RBACPorRolPermission)
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def auditar(self, contacto, accion, campos):
        registrar_bitacora_inmutable(
            usuario=self.request.user,
            entidad_afectada="contactos",
            id_registro_afectado=contacto.pk,
            accion=accion,
            motivo="Mantención de contactos",
            valor_nuevo={
                "activo": contacto.activo, "es_principal": contacto.es_principal, "campos": campos,
            },
            ip_origen=self.request.META.get("REMOTE_ADDR"),
        )


class ContactoListaView(ContactoBaseView, generics.ListCreateAPIView):
    def get_queryset(self):
        filtro = FiltrosContactoSerializer(data=self.request.query_params.dict())
        filtro.is_valid(raise_exception=True)
        return super().get_queryset().filter(**filtro.validated_data)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        contacto = serializer.save()
        self.auditar(contacto, "CREAR_CONTACTO", list(serializer.validated_data))


class ContactoFichaView(ContactoBaseView, generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "PATCH":
            return queryset.select_for_update(of=("self",))
        return queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        campos = [
            campo for campo, valor in serializer.validated_data.items()
            if getattr(serializer.instance, campo) != valor
        ]
        if campos:
            contacto = serializer.save()
            self.auditar(contacto, "EDITAR_CONTACTO", campos)


urlpatterns = [
    path("contactos/", ContactoListaView.as_view(), name="maestros-contactos"),
    path("contactos/<int:pk>/", ContactoFichaView.as_view(), name="maestros-contacto"),
]
