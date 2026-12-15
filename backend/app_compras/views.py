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
from .guias import GuiaYaFacturada, GuiasSinConfiguracion, conciliacion_habilitada
from .listado import pagina_compras, parametros_listado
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


class GuiasPendientesDeConfiguracion(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Las guías requieren aplicar database/06_conciliar_guias.sql."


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
            raise ValidationError({"tipo_doc": "Selecciona FACTURA, BOLETA o GUIA_DESPACHO."})

        propios = request.user.rol.nombre_rol == ROL_BODEGA
        termino, pagina, cantidad, paginado = parametros_listado(request)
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
                  AND (%s = '' OR strpos(lower(d.folio_documento || ' ' || p.razon_social), lower(%s)) > 0)
                ORDER BY d.fecha_ingreso DESC, d.id_documento_compra DESC
                LIMIT %s OFFSET %s
                """,
                (tipo_doc, propios, request.user.pk, termino, termino, cantidad + paginado, (pagina - 1) * cantidad),
            )
            columnas = [columna[0] for columna in cursor.description]
            compras = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
            if compras and tipo_doc != "BOLETA" and conciliacion_habilitada(cursor):
                compras_por_id = {compra["id_documento_compra"]: compra for compra in compras}
                if tipo_doc == "FACTURA":
                    cursor.execute(
                        """
                        SELECT id_factura, id_guia FROM facturas_guias_compra
                        WHERE id_factura = ANY(%s) ORDER BY id_guia
                        """,
                        (list(compras_por_id),),
                    )
                    for id_factura, id_guia in cursor.fetchall():
                        compras_por_id[id_factura].setdefault("ids_guias", []).append(id_guia)
                elif not propios:
                    cursor.execute(
                        """
                        SELECT id_guia, id_factura FROM facturas_guias_compra
                        WHERE id_guia = ANY(%s) AND conciliada_en IS NOT NULL
                        """,
                        (list(compras_por_id),),
                    )
                    for id_guia, id_factura in cursor.fetchall():
                        compras_por_id[id_guia]["id_factura_conciliada"] = id_factura

        return Response(pagina_compras(CompraResumenSerializer(compras, many=True).data, pagina, cantidad, paginado))

    def post(self, request):
        return self.guardar(request)

    def guardar(self, request, id_documento=None):
        serializer = CompraBorradorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        if datos.get("ids_guias") and request.user.rol.nombre_rol == ROL_BODEGA:
            raise PermissionDenied("Solo Administración y Finanzas pueden asociar guías a una factura.")
        if not confirmacion_habilitada():
            raise ComprasPendientesDeConfiguracion()
        if datos["tipo_doc"] == "GUIA_DESPACHO" or datos.get("ids_guias"):
            with connection.cursor() as cursor:
                if not conciliacion_habilitada(cursor):
                    raise GuiasPendientesDeConfiguracion()

        try:
            compra = guardar_compra(datos, request.user.pk, id_documento=id_documento,
                                    solo_propias=request.user.rol.nombre_rol == ROL_BODEGA)
        except LookupError as error:
            raise NotFound(str(error)) from error
        except GuiaYaFacturada as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        except IntegrityError as error:
            detalle = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
            if detalle == "uq_doc_compra_proveedor_folio":
                tipo_doc = datos["tipo_doc"].lower().replace("_", " ")
                return Response(
                    {"detail": f"Ya existe una {tipo_doc} con ese folio para el proveedor."},
                    status=status.HTTP_409_CONFLICT,
                )
            raise

        return Response(
            CompraResumenSerializer(compra).data,
            status=status.HTTP_200_OK if id_documento else status.HTTP_201_CREATED
        )


class BorradorCompraDetalleView(DocumentoCompraView):
    http_method_names = ["get", "patch", "head", "options"]

    def get(self, request, id_documento):
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT tipo_doc, id_proveedor, folio_documento, fecha_emision, fecha_vencimiento,
                       descuento_general_pct, desc_pronto_pago_pct
                FROM documentos_compra WHERE id_documento_compra = %s AND estado_documento = 'BORRADOR'
                  AND tipo_doc IN ('FACTURA', 'BOLETA', 'GUIA_DESPACHO') AND (NOT %s OR id_usuario_creador = %s)
                """, (id_documento, request.user.rol.nombre_rol == ROL_BODEGA, request.user.pk))
            documento = cursor.fetchone()
            if not documento:
                raise NotFound("No se encontró el borrador.")
            datos = dict(zip((col[0] for col in cursor.description), documento))
            cursor.execute("""
                SELECT id_articulo, cantidad, precio_unitario_lista, desc_1_pct, desc_2_pct, desc_3_pct
                FROM lineas_compra WHERE id_documento_compra = %s ORDER BY id_linea_compra
                """, (id_documento,))
            columnas = [col[0] for col in cursor.description]
            datos["lineas"] = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
            if request.user.rol.nombre_rol != ROL_BODEGA and datos["tipo_doc"] == "FACTURA" and conciliacion_habilitada(cursor):
                cursor.execute("SELECT id_guia FROM facturas_guias_compra WHERE id_factura = %s ORDER BY id_guia", (id_documento,))
                datos["ids_guias"] = [fila[0] for fila in cursor.fetchall()]
        return Response(datos)

    def patch(self, request, id_documento):
        return self.guardar(request, id_documento)


class ConfirmacionCompraView(APIView):
    permission_classes = [RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_FINANZAS)

    def post(self, request, id_documento):
        if not confirmacion_habilitada():
            raise ComprasPendientesDeConfiguracion()
        connection.ensure_connection()
        try:
            aplicada = confirmar_compra(connection.connection, id_documento, request.user.pk)
        except GuiaYaFacturada as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        except GuiasSinConfiguracion as error:
            raise GuiasPendientesDeConfiguracion() from error
        except PermissionError as error:
            raise PermissionDenied(str(error)) from error
        except ValueError as error:
            raise ValidationError(str(error)) from error

        return Response({
            "id_documento_compra": id_documento,
            "estado_documento": "CONFIRMADO",
            "aplicada": aplicada,
        })
