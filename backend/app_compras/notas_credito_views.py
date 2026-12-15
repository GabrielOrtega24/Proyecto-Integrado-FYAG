from decimal import Decimal

from django.db import connection
from psycopg import errors
from psycopg.rows import dict_row
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
)

from .listado import pagina_compras, parametros_listado
from .notas_credito import (
    confirmar_nota_credito,
    crear_nota_credito,
    esquema_notas_credito_habilitado,
    lineas_devolvibles,
    listar_notas_credito,
)


class LineaNotaCreditoSerializer(serializers.Serializer):
    id_linea_factura = serializers.IntegerField(min_value=1, max_value=2147483647)
    cantidad = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01"),
    )


class NotaCreditoBorradorSerializer(serializers.Serializer):
    id_factura = serializers.IntegerField(min_value=1, max_value=2147483647)
    folio_documento = serializers.CharField(max_length=40)
    fecha_emision = serializers.DateField()
    motivo = serializers.CharField(max_length=1000)
    lineas = LineaNotaCreditoSerializer(many=True, allow_empty=False, max_length=100)

    def validate_lineas(self, lineas):
        ids = {linea["id_linea_factura"] for linea in lineas}
        if len(ids) != len(lineas):
            raise ValidationError("Indica cada línea original una sola vez por nota.")
        return lineas


class LineaDevolvibleSerializer(serializers.Serializer):
    id_linea_factura = serializers.IntegerField()
    id_articulo = serializers.IntegerField()
    articulo = serializers.CharField()
    cantidad = serializers.DecimalField(max_digits=12, decimal_places=2)
    saldo_devolvible = serializers.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario_tasado = serializers.DecimalField(max_digits=12, decimal_places=2)


class NotaCreditoResumenSerializer(serializers.Serializer):
    id_documento_compra = serializers.IntegerField()
    id_factura = serializers.IntegerField(required=False, allow_null=True)
    folio_documento = serializers.CharField(required=False)
    fecha_emision = serializers.DateField(required=False)
    estado_documento = serializers.CharField()
    id_usuario_creador = serializers.IntegerField(required=False)
    id_confirmador_nc = serializers.IntegerField(required=False, allow_null=True)
    fecha_confirmacion_nc = serializers.DateTimeField(required=False, allow_null=True)
    valor_devolucion = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_neto_final = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_iva_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    monto_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    motivo = serializers.CharField(required=False, allow_null=True)


class NotasCreditoPendientesDeConfiguracion(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Las notas de crédito requieren la actualización SQL 05."


class NotaCreditoBaseView(APIView):
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not request.user.rol.activo:
            raise PermissionDenied("El rol del usuario está inactivo.")
        if connection.vendor != "postgresql":
            raise NotasCreditoPendientesDeConfiguracion()
        with connection.cursor() as cursor:
            if not esquema_notas_credito_habilitado(cursor):
                raise NotasCreditoPendientesDeConfiguracion()


class NotaCreditoView(NotaCreditoBaseView):
    def get(self, request):
        termino, pagina, cantidad, paginado = parametros_listado(request)
        with connection.connection.cursor(row_factory=dict_row) as cursor:
            notas = listar_notas_credito(cursor, termino=termino, limite=cantidad+paginado, offset=(pagina-1)*cantidad)
        return Response(pagina_compras(NotaCreditoResumenSerializer(notas, many=True).data, pagina, cantidad, paginado))

    def post(self, request):
        return self.guardar(request)

    def guardar(self, request, id_nota=None):
        serializer = NotaCreditoBorradorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            nota = crear_nota_credito(connection.connection, serializer.validated_data, request.user.pk, id_nota=id_nota)
        except LookupError as error:
            raise NotFound(str(error)) from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
        except PermissionError as error:
            raise PermissionDenied(str(error)) from error
        except errors.UniqueViolation as error:
            if error.diag.constraint_name != "uq_doc_compra_proveedor_folio":
                raise
            return Response(
                {"detail": "Ya existe una nota de crédito con ese folio para el proveedor."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(NotaCreditoResumenSerializer(nota).data, status=status.HTTP_200_OK if id_nota else status.HTTP_201_CREATED)


class BorradorNotaDetalleView(NotaCreditoView):
    http_method_names = ["get", "patch", "head", "options"]

    def get(self, request, id_nota):
        with connection.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT id_documento_referencia AS id_factura, folio_documento, fecha_emision, observaciones AS motivo
                FROM documentos_compra WHERE id_documento_compra=%s AND tipo_doc='NOTA_CREDITO' AND estado_documento='BORRADOR'
                """, (id_nota,))
            nota = cursor.fetchone()
            if not nota:
                raise NotFound("No se encontró el borrador.")
            cursor.execute("""
                SELECT d.id_linea_factura, l.cantidad FROM lineas_compra AS l
                JOIN devoluciones_nota_credito AS d ON d.id_linea_credito = l.id_linea_compra
                WHERE l.id_documento_compra=%s ORDER BY l.id_linea_compra
                """, (id_nota,))
            nota["lineas"] = cursor.fetchall()
        return Response(nota)

    def patch(self, request, id_nota):
        return self.guardar(request, id_nota)


class LineasDevolviblesView(NotaCreditoBaseView):
    def get(self, request, id_factura):
        try:
            lineas = lineas_devolvibles(connection.connection, id_factura)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        return Response(LineaDevolvibleSerializer(lineas, many=True).data)


class ConfirmacionNotaCreditoView(NotaCreditoBaseView):
    def post(self, request, id_nota):
        try:
            aplicada = confirmar_nota_credito(connection.connection, id_nota, request.user.pk)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        except PermissionError as error:
            raise PermissionDenied(str(error)) from error
        return Response({
            "id_documento_compra": id_nota,
            "estado_documento": "CONFIRMADO",
            "aplicada": aplicada,
        })
