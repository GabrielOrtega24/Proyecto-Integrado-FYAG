"""Vistas de Cuentas por Cobrar / Pagar y abonos (CU-10), dentro de `app_presupuestos`."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_CONSULTA,
    ROL_FINANZAS,
)

from .finanzas_serializers import (
    CuentaPorCobrarSerializer,
    CuentaPorPagarSerializer,
    PagoSerializer,
    RegistrarCobroClienteSerializer,
    RegistrarPagoProveedorSerializer,
)
from .finanzas_services import (
    listar_cuentas_por_cobrar,
    listar_cuentas_por_pagar,
    registrar_cobro_cliente,
    registrar_pago_proveedor,
)


ROLES_LECTURA_FINANZAS = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_CONSULTA)
ROLES_REGISTRO_ABONO = (ROL_ADMIN_GENERAL, ROL_FINANZAS)


class CuentasPorPagarView(APIView):
    """GET /api/v1/finanzas/cuentas-por-pagar/ — documentos confirmados con saldo."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_FINANZAS

    def get(self, request):
        filas = listar_cuentas_por_pagar()
        return Response(CuentaPorPagarSerializer(filas, many=True).data, status=status.HTTP_200_OK)


class RegistrarPagoProveedorView(APIView):
    """POST /api/v1/finanzas/cuentas-por-pagar/<id>/pagos/ — abono a proveedor."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_REGISTRO_ABONO

    def post(self, request, id_documento_compra: int):
        serializer = RegistrarPagoProveedorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pago = registrar_pago_proveedor(
            usuario=request.user,
            id_documento_compra=id_documento_compra,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(PagoSerializer(pago).data, status=status.HTTP_201_CREATED)


class CuentasPorCobrarView(APIView):
    """GET /api/v1/finanzas/cuentas-por-cobrar/ — obras con monto y saldo por cobrar."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_LECTURA_FINANZAS

    def get(self, request):
        filas = listar_cuentas_por_cobrar()
        return Response(CuentaPorCobrarSerializer(filas, many=True).data, status=status.HTTP_200_OK)


class RegistrarCobroClienteView(APIView):
    """POST /api/v1/finanzas/cuentas-por-cobrar/<id_obra>/pagos/ — abono de cliente."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = ROLES_REGISTRO_ABONO

    def post(self, request, id_obra: int):
        serializer = RegistrarCobroClienteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pago = registrar_cobro_cliente(
            usuario=request.user,
            id_obra=id_obra,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **serializer.validated_data,
        )
        return Response(PagoSerializer(pago).data, status=status.HTTP_201_CREATED)
