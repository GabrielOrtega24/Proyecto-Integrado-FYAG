from django.db.models import Q
from django.http import HttpResponse
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from app_auth.permissions import (
    ProhibirBorradoFisicoPermission,
    RBACPorRolPermission,
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_maestros.models import Articulo
from app_maestros.serializers import ArticuloTecnicoSerializer
from app_obras.models import Obra

from .models import ConsumoMaterial, HojaServicio
from .serializers import (
    ConsumoMaterialDetalleSerializer,
    EvidenciaDetalleSerializer,
    HojaServicioCreacionSerializer,
    HojaServicioDetalleSerializer,
    ObraTecnicoSerializer,
    SubidaEvidenciaSerializer,
)
from .services import adjuntar_evidencia_hoja, registrar_o_sincronizar_hoja_servicio
from .comprobante import despachar_comprobante, generar_comprobante_pdf


class MisObrasTecnicoView(generics.ListAPIView):
    """
    GET /api/v1/field/my-works/ — Obras activas asignadas al técnico (RN-15: sin costos).
    """

    serializer_class = ObraTecnicoSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_ADMIN_GENERAL)
    pagination_class = None

    def get_queryset(self):
        qs = Obra.objects.select_related("cliente").filter(estado_actual="EN_PROCESO").order_by("codigo_obra")
        if self.request.user.rol.nombre_rol == ROL_TECNICO:
            qs = qs.filter(tecnico_responsable=self.request.user)
        return qs


class CatalogoTecnicoView(generics.ListAPIView):
    """
    GET /api/v1/field/catalog/ — Catálogo técnico para terreno/QR sin PMP ni precios (RN-15).
    """

    serializer_class = ArticuloTecnicoSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_SUPERVISOR, ROL_CONSULTA)
    pagination_class = None

    def get_queryset(self):
        qs = Articulo.objects.filter(activo=True).select_related("categoria").order_by("nombre")
        code = (self.request.query_params.get("code") or "").strip()
        search = (self.request.query_params.get("search") or "").strip()
        if code:
            qs = qs.filter(Q(codigo_sku__iexact=code) | Q(codigo_barras__iexact=code))
        elif search:
            qs = qs.filter(
                Q(nombre__icontains=search)
                | Q(codigo_sku__icontains=search)
                | Q(codigo_barras__icontains=search)
            )
        return qs


class HojaServicioListCreateView(APIView):
    """
    GET /api/v1/field/sheets/ — Lista hojas de servicio según rol.
    POST /api/v1/field/sheets/ — Registra hoja de servicio (online o con UUID offline).
    """

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_SUPERVISOR, ROL_ADMIN_GENERAL, ROL_CONSULTA)

    def get_permissions(self):
        if self.request.method == "POST":
            self.roles_permitidos = (ROL_TECNICO, ROL_ADMIN_GENERAL)
        else:
            self.roles_permitidos = (ROL_TECNICO, ROL_SUPERVISOR, ROL_ADMIN_GENERAL, ROL_CONSULTA)
        return super().get_permissions()

    def get(self, request):
        qs = HojaServicio.objects.select_related("obra", "tecnico").prefetch_related(
            "checklists", "consumos__articulo", "evidencias"
        )
        rol_usuario = request.user.rol.nombre_rol
        if rol_usuario == ROL_TECNICO:
            qs = qs.filter(tecnico=request.user)
        elif rol_usuario == ROL_SUPERVISOR:
            qs = qs.filter(obra__supervisor=request.user)

        id_obra = request.query_params.get("obra")
        if id_obra:
            qs = qs.filter(obra_id=id_obra)

        return Response(HojaServicioDetalleSerializer(qs, many=True).data)

    def post(self, request):
        serializer = HojaServicioCreacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hoja, creada = registrar_o_sincronizar_hoja_servicio(
            usuario=request.user,
            datos=serializer.validated_data,
            ip_origen=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            HojaServicioDetalleSerializer(hoja).data,
            status=status.HTTP_201_CREATED if creada else status.HTTP_200_OK,
        )


class SincronizarOfflineView(APIView):
    """
    POST /api/v1/field/sheets/sync/ — Sincroniza una o varias hojas guardadas en IndexedDB (RN-19).
    """

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_ADMIN_GENERAL)

    def post(self, request):
        lote = request.data.get("hojas") if isinstance(request.data, dict) and "hojas" in request.data else [request.data]
        if not isinstance(lote, list) or not lote:
            return Response(
                {"error": "Debe enviar al menos una hoja de servicio para sincronizar."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        resultados = []
        for item in lote:
            payload = {**item, "sincronizado_offline": True} if isinstance(item, dict) else item
            serializer = HojaServicioCreacionSerializer(data=payload)
            serializer.is_valid(raise_exception=True)
            hoja, creada = registrar_o_sincronizar_hoja_servicio(
                usuario=request.user,
                datos=serializer.validated_data,
                ip_origen=request.META.get("REMOTE_ADDR"),
            )
            discrepancias = hoja.consumos.filter(alerta_discrepancia_stock=True).count()
            resultados.append(
                {
                    "id_hoja_servicio": hoja.pk,
                    "uuid_offline_pwa": str(hoja.uuid_offline_pwa),
                    "creada": creada,
                    "duplicado_idempotente": not creada,
                    "discrepancias_stock": discrepancias,
                }
            )

        return Response({"sincronizadas": len(resultados), "resultados": resultados}, status=status.HTTP_200_OK)


class HojaServicioDetalleView(APIView):
    """GET /api/v1/field/sheets/<id_hoja>/ — Detalle completo de una hoja de servicio."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_SUPERVISOR, ROL_ADMIN_GENERAL, ROL_CONSULTA)

    def get(self, request, id_hoja: int):
        try:
            hoja = (
                HojaServicio.objects.select_related("obra", "tecnico")
                .prefetch_related("checklists", "consumos__articulo", "evidencias")
                .get(pk=id_hoja)
            )
        except HojaServicio.DoesNotExist as error:
            raise NotFound("La hoja de servicio no existe.") from error

        rol_usuario = request.user.rol.nombre_rol
        if rol_usuario == ROL_TECNICO and hoja.tecnico_id != request.user.pk:
            raise PermissionDenied("Solo puede consultar sus propias hojas de servicio.")
        if rol_usuario == ROL_SUPERVISOR and hoja.obra.supervisor_id != request.user.pk:
            raise PermissionDenied("Solo puede consultar hojas de servicio de sus propias obras.")

        return Response(HojaServicioDetalleSerializer(hoja).data)


class SubirEvidenciaView(APIView):
    """
    POST /api/v1/field/sheets/<id_hoja>/evidence/ — Sube foto WebP, firma PNG o PDF (Ley N° 19.799).
    """

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_ADMIN_GENERAL)
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, id_hoja: int):
        serializer = SubidaEvidenciaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        email_cliente = datos.pop("email_cliente", "")
        evidencia = adjuntar_evidencia_hoja(
            usuario=request.user,
            id_hoja_servicio=id_hoja,
            ip_origen=request.META.get("REMOTE_ADDR"),
            **datos,
        )
        if evidencia.tipo_evidencia == "FIRMA_PNG":
            despachar_comprobante(evidencia.hoja_servicio, email_cliente=email_cliente)
        return Response(EvidenciaDetalleSerializer(evidencia).data, status=status.HTTP_201_CREATED)


class HojaServicioComprobanteView(APIView):
    """GET /api/v1/field/sheets/<id_hoja>/receipt/ — Comprobante PDF de la hoja firmada."""

    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_TECNICO, ROL_SUPERVISOR, ROL_ADMIN_GENERAL, ROL_CONSULTA)

    def get(self, request, id_hoja: int):
        try:
            hoja = (
                HojaServicio.objects.select_related("obra", "obra__cliente", "tecnico")
                .prefetch_related("consumos__articulo", "checklists", "evidencias")
                .get(pk=id_hoja)
            )
        except HojaServicio.DoesNotExist as error:
            raise NotFound("La hoja de servicio no existe.") from error

        rol_usuario = request.user.rol.nombre_rol
        if rol_usuario == ROL_TECNICO and hoja.tecnico_id != request.user.pk:
            raise PermissionDenied("Solo puede consultar sus propias hojas de servicio.")
        if rol_usuario == ROL_SUPERVISOR and hoja.obra.supervisor_id != request.user.pk:
            raise PermissionDenied("Solo puede consultar hojas de servicio de sus propias obras.")

        if not hoja.evidencias.filter(tipo_evidencia="FIRMA_PNG").exists():
            raise ValidationError(
                {"detail": "La hoja de servicio aún no tiene firma del cliente."}
            )

        pdf = generar_comprobante_pdf(hoja)
        respuesta = HttpResponse(pdf, content_type="application/pdf")
        respuesta["Content-Disposition"] = (
            f'attachment; filename="comprobante-hoja-{hoja.pk}.pdf"'
        )
        return respuesta


class DiscrepanciasStockView(generics.ListAPIView):
    """
    GET /api/v1/field/discrepancies/ — Alertas de consumo offline sin stock para Bodega (RN-19).
    """

    serializer_class = ConsumoMaterialDetalleSerializer
    permission_classes = [ProhibirBorradoFisicoPermission, RBACPorRolPermission]
    roles_permitidos = (ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_SUPERVISOR, ROL_CONSULTA)
    pagination_class = None

    def get_queryset(self):
        qs = (
            ConsumoMaterial.objects.filter(alerta_discrepancia_stock=True)
            .select_related("articulo", "hoja_servicio__obra")
            .order_by("-id_consumo")
        )
        if self.request.user.rol.nombre_rol == ROL_SUPERVISOR:
            qs = qs.filter(hoja_servicio__obra__supervisor=self.request.user)
        return qs
