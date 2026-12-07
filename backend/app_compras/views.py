from django.db import IntegrityError, connection
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    RBACPorRolPermission, ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_FINANZAS,
)

from .borradores import TIPOS_COMPRA_AFECTA, confirmacion_habilitada, guardar_compra
from .confirmacion import confirmar_compra
from .serializers import CompraBorradorSerializer, CompraResumenSerializer


class PrecioHistoricoSerializer(serializers.Serializer):
    id_documento_compra = serializers.IntegerField()
    folio_documento = serializers.CharField()
    fecha_actualizacion = serializers.DateTimeField()
    costo_unitario_tasado = serializers.DecimalField(max_digits=12, decimal_places=2)
    precio_lista_referencia = serializers.DecimalField(max_digits=12, decimal_places=2)


class HistorialPreciosArticuloView(APIView):
    permission_classes = [RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    # Devuelve los tres precios confirmados más recientes del artículo.
    def get(self, request, id_articulo):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM articulos WHERE id_articulo = %s", (id_articulo,)
            )
            if cursor.fetchone() is None:
                raise NotFound("El artículo no existe.")

            # La marca provisional solo está presente en los esquemas actualizados.
            cursor.execute(
                """
                SELECT h.id_documento_compra, d.folio_documento, h.fecha_actualizacion,
                       h.costo_unitario_tasado, h.precio_lista_referencia
                FROM historial_precios_compra AS h
                JOIN documentos_compra AS d USING (id_documento_compra)
                WHERE h.id_articulo = %s
                  AND d.estado_documento = 'CONFIRMADO'
                  AND d.tipo_doc IN ('FACTURA', 'BOLETA', 'GUIA_DESPACHO')
                  AND (to_jsonb(h) ->> 'provisional') IS DISTINCT FROM 'true'
                ORDER BY h.fecha_actualizacion DESC, h.id_historial_precio DESC
                LIMIT 3
                """,
                (id_articulo,),
            )
            columnas = [columna[0] for columna in cursor.description]
            precios = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]

        return Response(PrecioHistoricoSerializer(precios, many=True).data)


class ComprasPendientesDeConfiguracion(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Compras requiere la actualización del historial de precios."


class ProveedoresCompraView(APIView):
    permission_classes = [RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_BODEGA)

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id_proveedor, razon_social FROM proveedores WHERE activo "
                "ORDER BY razon_social, id_proveedor"
            )
            return Response([
                {"id_proveedor": id_proveedor, "razon_social": razon_social}
                for id_proveedor, razon_social in cursor.fetchall()
            ])


class DocumentoCompraView(APIView):
    permission_classes = [RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_BODEGA)

    def get(self, request):
        tipo_doc = request.query_params.get("tipo_doc", "FACTURA")
        if tipo_doc not in TIPOS_COMPRA_AFECTA:
            raise ValidationError({"tipo_doc": "Selecciona FACTURA o BOLETA."})

        propios = request.user.rol.nombre_rol == ROL_BODEGA
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT d.id_documento_compra, d.tipo_doc, d.folio_documento,
                       p.razon_social AS proveedor,
                       d.fecha_emision, d.estado_documento, d.subtotal_neto,
                       d.monto_neto_final, d.monto_iva_total, d.monto_total
                FROM documentos_compra AS d
                JOIN proveedores AS p USING (id_proveedor)
                WHERE d.tipo_doc = %s
                  AND (NOT %s OR d.id_usuario_creador = %s)
                ORDER BY d.fecha_ingreso DESC, d.id_documento_compra DESC
                LIMIT 50
                """,
                (tipo_doc, propios, request.user.pk),
            )
            columnas = [columna[0] for columna in cursor.description]
            compras = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
        return Response(CompraResumenSerializer(compras, many=True).data)

    def post(self, request):
        serializer = CompraBorradorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not confirmacion_habilitada():
            raise ComprasPendientesDeConfiguracion()

        try:
            compra = guardar_compra(serializer.validated_data, request.user.pk)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        except IntegrityError as error:
            detalle = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
            if detalle == "uq_doc_compra_proveedor_folio":
                tipo_doc = serializer.validated_data["tipo_doc"].lower()
                return Response(
                    {"detail": f"Ya existe una {tipo_doc} con ese folio para el proveedor."},
                    status=status.HTTP_409_CONFLICT,
                )
            raise

        return Response(
            CompraResumenSerializer(compra).data, status=status.HTTP_201_CREATED
        )


class ConfirmacionCompraView(APIView):
    permission_classes = [RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def post(self, request, id_documento):
        if not confirmacion_habilitada():
            raise ComprasPendientesDeConfiguracion()
        connection.ensure_connection()
        try:
            aplicada = confirmar_compra(connection.connection, id_documento, request.user.pk)
        except PermissionError as error:
            raise PermissionDenied(str(error)) from error
        except ValueError as error:
            raise ValidationError(str(error)) from error

        return Response({
            "id_documento_compra": id_documento,
            "estado_documento": "CONFIRMADO",
            "aplicada": aplicada,
        })
