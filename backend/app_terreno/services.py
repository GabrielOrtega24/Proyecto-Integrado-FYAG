"""
Servicios transaccionales de Operación en Terreno (PWA):
- Registro y sincronización offline idempotente por `uuid_offline_pwa` (RN-19, A08).
- Imputación de consumos de material con bloqueo `SELECT ... FOR UPDATE` y alertas de discrepancia.
- Validación de evidencias multimedia (MIME real, tamaño WebP, SHA-256 y RUT firmante).
"""

import hashlib
import io
import math
import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from app_auditoria.services import registrar_bitacora_inmutable
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_SUPERVISOR, ROL_TECNICO
from app_auth.validators import validar_rut_chileno
from app_cardex.models import EgresoObra, MovimientoCardex
from app_maestros.models import Articulo
from app_obras.models import Obra

from .models import Checklist, ConsumoMaterial, Evidencia, HojaServicio


MAX_FOTO_WEBP_BYTES = 300 * 1024  # RNF-03: fotografías comprimidas < 300 KB
MAX_EVIDENCIA_BYTES = 2 * 1024 * 1024  # OWASP A10: límite máximo de carga 2 MB


def _evaluar_aprobacion_checklist(respuestas: dict) -> bool:
    """Retorna False si cualquier parámetro de botonera fue marcado como FALLA."""
    if not isinstance(respuestas, dict):
        return False
    for valor in respuestas.values():
        if isinstance(valor, dict):
            if not _evaluar_aprobacion_checklist(valor):
                return False
        elif str(valor).strip().upper() == "FALLA":
            return False
    return True


def _registrar_consumo_en_terreno(
    *,
    hoja: HojaServicio,
    obra: Obra,
    usuario,
    id_articulo: int,
    cantidad: Decimal,
    sincronizado_offline: bool,
    ip_origen: Optional[str],
) -> ConsumoMaterial:
    """
    Procesa un consumo de material reportado desde terreno:
    - Si hay stock disponible, rebaja inventario a PMP e imputa a la obra (RN-14, RN-17).
    - Si falta stock durante una sincronización offline, registra el consumo con
      `alerta_discrepancia_stock=True` sin bloquear al técnico ni dejar stock negativo (RN-19).
    """
    try:
        articulo = Articulo.objects.select_for_update().get(pk=id_articulo, activo=True)
    except Articulo.DoesNotExist as error:
        raise NotFound(f"El artículo {id_articulo} no existe o está inactivo.") from error

    cantidad = cantidad.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    disponible = articulo.stock_disponible

    if disponible < cantidad:
        if not sincronizado_offline:
            raise serializers.ValidationError(
                f"RN-17: Stock insuficiente para {articulo.codigo_sku}. Disponible: {disponible}."
            )

        observacion = (
            f"RN-19 Discrepancia offline: técnico reportó {cantidad} u. de {articulo.codigo_sku}, "
            f"disponible en bodega {disponible} u. Pendiente revisión de Bodega."
        )[:200]
        consumo = ConsumoMaterial.objects.create(
            hoja_servicio=hoja,
            articulo=articulo,
            cantidad_utilizada=cantidad,
            alerta_discrepancia_stock=True,
            observacion_discrepancia=observacion,
        )
        registrar_bitacora_inmutable(
            usuario=usuario,
            entidad_afectada="consumos_material",
            id_registro_afectado=consumo.pk,
            accion="DISCREPANCIA_STOCK_OFFLINE",
            valor_nuevo={
                "obra": obra.codigo_obra,
                "sku": articulo.codigo_sku,
                "cantidad_reportada": str(cantidad),
                "stock_disponible": str(disponible),
                "uuid_offline_pwa": str(hoja.uuid_offline_pwa),
            },
            motivo=observacion,
            ip_origen=ip_origen,
        )
        return consumo

    stock_anterior = articulo.stock_fisico
    nuevo_stock = (stock_anterior - cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    costo_pmp = (cantidad * articulo.costo_promedio_pmp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    valor_lista = (cantidad * articulo.precio_lista).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    articulo.stock_fisico = nuevo_stock
    articulo.save(update_fields=["stock_fisico"])

    obra.costo_acumulado_real = (obra.costo_acumulado_real + costo_pmp).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    obra.save(update_fields=["costo_acumulado_real"])

    movimiento = MovimientoCardex.objects.create(
        articulo=articulo,
        usuario=usuario,
        obra=obra,
        tipo_movimiento="EGRESO_OBRA",
        cantidad=-cantidad,
        saldo_stock_resultante=nuevo_stock,
        costo_pmp_momento=articulo.costo_promedio_pmp,
        precio_lista_momento=articulo.precio_lista,
        observaciones=f"Consumo en terreno Hoja #{hoja.pk} ({obra.codigo_obra})",
    )

    EgresoObra.objects.create(
        obra=obra,
        movimiento=movimiento,
        articulo=articulo,
        cantidad_despachada=cantidad,
        costo_imputado_pmp=costo_pmp,
        valor_imputado_lista=valor_lista,
        receptor_nombre=usuario.nombre_completo,
    )

    return ConsumoMaterial.objects.create(
        hoja_servicio=hoja,
        articulo=articulo,
        cantidad_utilizada=cantidad,
        alerta_discrepancia_stock=False,
    )


@transaction.atomic
def registrar_o_sincronizar_hoja_servicio(
    *,
    usuario,
    datos: dict,
    ip_origen: Optional[str] = None,
) -> tuple[HojaServicio, bool]:
    """
    Crea una Hoja de Servicio o sincroniza de forma idempotente una cola offline PWA
    mediante `uuid_offline_pwa`. Retorna `(hoja_servicio, creada)`.
    """
    uuid_pwa = datos.get("uuid_offline_pwa") or uuid.uuid4()
    existente = (
        HojaServicio.objects.select_for_update()
        .select_related("obra", "tecnico")
        .filter(uuid_offline_pwa=uuid_pwa)
        .first()
    )
    if existente is not None:
        if existente.tecnico_id != usuario.pk and usuario.rol.nombre_rol != ROL_ADMIN_GENERAL:
            raise PermissionDenied("El identificador offline pertenece a otro técnico.")
        if existente.obra_id != datos["id_obra"]:
            raise serializers.ValidationError(
                {"uuid_offline_pwa": "El UUID ya fue sincronizado para una obra diferente."}
            )
        return existente, False

    try:
        obra = Obra.objects.select_for_update().get(pk=datos["id_obra"])
    except Obra.DoesNotExist as error:
        raise NotFound("La obra indicada no existe.") from error

    rol_usuario = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol_usuario == ROL_TECNICO and obra.tecnico_responsable_id != usuario.pk:
        raise PermissionDenied("Solo puede registrar hojas de servicio en sus obras asignadas.")
    if rol_usuario == ROL_SUPERVISOR and obra.supervisor_id != usuario.pk:
        raise PermissionDenied("El supervisor solo puede registrar hojas en sus propias obras.")

    if obra.estado_actual != "EN_PROCESO":
        raise serializers.ValidationError(
            f"RN-10 / RN-18: La obra {obra.codigo_obra} no está EN_PROCESO (estado: {obra.estado_actual})."
        )

    horas = Decimal(str(datos.get("horas_hombre_registradas", "0.00"))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    sincronizado_offline = bool(datos.get("sincronizado_offline", False))

    hoja = HojaServicio.objects.create(
        obra=obra,
        tecnico=usuario,
        uuid_offline_pwa=uuid_pwa,
        fecha_inicio=datos.get("fecha_inicio") or timezone.now(),
        fecha_termino=datos.get("fecha_termino"),
        horas_hombre_registradas=horas,
        gps_latitud=datos.get("gps_latitud"),
        gps_longitud=datos.get("gps_longitud"),
        sincronizado_offline=sincronizado_offline,
        observaciones=datos.get("observaciones"),
    )

    if horas > Decimal("0.00"):
        obra.horas_hombre_totales = (obra.horas_hombre_totales + horas).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        obra.save(update_fields=["horas_hombre_totales"])

    for item_checklist in datos.get("checklists", []):
        respuestas = item_checklist["respuestas_botones_json"]
        aprobado = item_checklist.get("aprobado_operativo")
        if aprobado is None:
            aprobado = _evaluar_aprobacion_checklist(respuestas)
        Checklist.objects.create(
            hoja_servicio=hoja,
            tipo_equipo_frigorifico=item_checklist["tipo_equipo_frigorifico"],
            respuestas_botones_json=respuestas,
            aprobado_operativo=bool(aprobado),
        )

    for item_consumo in datos.get("consumos", []):
        _registrar_consumo_en_terreno(
            hoja=hoja,
            obra=obra,
            usuario=usuario,
            id_articulo=item_consumo["id_articulo"],
            cantidad=Decimal(str(item_consumo["cantidad_utilizada"])),
            sincronizado_offline=sincronizado_offline,
            ip_origen=ip_origen,
        )

    for item_evidencia in datos.get("evidencias", []):
        firmante_rut = item_evidencia.get("firmante_rut")
        if firmante_rut:
            firmante_rut = validar_rut_chileno(firmante_rut)
        Evidencia.objects.create(
            hoja_servicio=hoja,
            tipo_evidencia=item_evidencia["tipo_evidencia"],
            s3_object_key_uri=item_evidencia["s3_object_key_uri"],
            hash_sha256_integridad=item_evidencia["hash_sha256_integridad"],
            peso_kb=item_evidencia["peso_kb"],
            firmante_nombre=item_evidencia.get("firmante_nombre"),
            firmante_rut=firmante_rut,
        )

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="hojas_servicio",
        id_registro_afectado=hoja.pk,
        accion="SINCRONIZAR_HOJA_OFFLINE" if sincronizado_offline else "CREAR_HOJA_SERVICIO",
        valor_nuevo={
            "obra": obra.codigo_obra,
            "uuid_offline_pwa": str(hoja.uuid_offline_pwa),
            "horas_hombre": str(horas),
            "sincronizado_offline": sincronizado_offline,
        },
        motivo="Registro de hoja de servicio en terreno",
        ip_origen=ip_origen,
    )
    return hoja, True


def validar_archivo_evidencia(archivo, tipo_evidencia: str) -> tuple[bytes, str, int]:
    """Valida tamaño, firma mágica MIME (OWASP A10) y calcula SHA-256 del archivo."""
    contenido = archivo.read(MAX_EVIDENCIA_BYTES + 1)
    tamano_bytes = len(contenido)
    if tamano_bytes == 0:
        raise serializers.ValidationError({"archivo": "El archivo enviado está vacío."})
    if tamano_bytes > MAX_EVIDENCIA_BYTES:
        raise serializers.ValidationError({"archivo": "El archivo excede el máximo permitido de 2 MB."})

    if tipo_evidencia == "FOTO_WEBP" and tamano_bytes > MAX_FOTO_WEBP_BYTES:
        raise serializers.ValidationError(
            {"archivo": "RNF-03: Las fotografías WebP deben estar comprimidas bajo 300 KB."}
        )

    if tipo_evidencia in ("FOTO_WEBP", "FIRMA_PNG"):
        formato_esperado = "WEBP" if tipo_evidencia == "FOTO_WEBP" else "PNG"
        try:
            with Image.open(io.BytesIO(contenido)) as img:
                img.verify()
                if (img.format or "").upper() != formato_esperado:
                    raise serializers.ValidationError(
                        {"archivo": f"El archivo no corresponde a una imagen válida {formato_esperado}."}
                    )
        except (UnidentifiedImageError, OSError) as error:
            raise serializers.ValidationError(
                {"archivo": f"Archivo corrupto o formato inválido para {tipo_evidencia}."}
            ) from error
    elif tipo_evidencia == "PDF_COMPROBANTE":
        if not contenido.startswith(b"%PDF"):
            raise serializers.ValidationError({"archivo": "El archivo no posee cabecera válida PDF."})

    sha256_hex = hashlib.sha256(contenido).hexdigest()
    peso_kb = max(1, math.ceil(tamano_bytes / 1024))
    return contenido, sha256_hex, peso_kb


@transaction.atomic
def adjuntar_evidencia_hoja(
    *,
    usuario,
    id_hoja_servicio: int,
    tipo_evidencia: str,
    archivo=None,
    s3_object_key_uri: Optional[str] = None,
    hash_sha256_integridad: Optional[str] = None,
    peso_kb: Optional[int] = None,
    firmante_nombre: Optional[str] = None,
    firmante_rut: Optional[str] = None,
    ip_origen: Optional[str] = None,
) -> Evidencia:
    """
    Adjunta una evidencia fotográfica WebP, firma digital Canvas PNG o comprobante PDF
    validando integridad SHA-256 y RUT del firmante (Ley N° 19.799).
    """
    try:
        hoja = HojaServicio.objects.select_for_update().select_related("obra").get(pk=id_hoja_servicio)
    except HojaServicio.DoesNotExist as error:
        raise NotFound("La hoja de servicio indicada no existe.") from error

    rol_usuario = getattr(getattr(usuario, "rol", None), "nombre_rol", None)
    if rol_usuario == ROL_TECNICO and hoja.tecnico_id != usuario.pk:
        raise PermissionDenied("Solo puede adjuntar evidencias en sus propias hojas de servicio.")

    if hoja.obra.estado_actual != "EN_PROCESO":
        raise serializers.ValidationError(
            "RN-10: No se pueden adjuntar evidencias a una obra que no está EN_PROCESO."
        )

    rut_normalizado = validar_rut_chileno(firmante_rut) if firmante_rut else None
    nombre_limpio = (firmante_nombre or "").strip() or None
    if tipo_evidencia == "FIRMA_PNG" and (not nombre_limpio or not rut_normalizado):
        raise serializers.ValidationError(
            {"firmante": "La firma digital (Ley N° 19.799) exige nombre y RUT válido del receptor."}
        )

    if archivo is not None:
        contenido, sha256_calculado, peso_calculado = validar_archivo_evidencia(archivo, tipo_evidencia)
        ext = {"FOTO_WEBP": "webp", "FIRMA_PNG": "png", "PDF_COMPROBANTE": "pdf"}[tipo_evidencia]
        ruta_relativa = f"obras/{hoja.obra.codigo_obra}/hoja_{hoja.pk}/{uuid.uuid4().hex}.{ext}"
        uri_final = default_storage.save(ruta_relativa, ContentFile(contenido))
        hash_final = sha256_calculado
        peso_final = peso_calculado
    else:
        uri_final = (s3_object_key_uri or "").strip()
        hash_final = (hash_sha256_integridad or "").strip().lower()
        peso_final = peso_kb
        if not uri_final or len(hash_final) != 64 or not peso_final or peso_final <= 0:
            raise serializers.ValidationError(
                "Debe adjuntar un archivo válido o indicar URI S3, hash SHA-256 (64 hex) y peso_kb > 0."
            )
        if tipo_evidencia == "FOTO_WEBP" and peso_final > 300:
            raise serializers.ValidationError(
                {"peso_kb": "RNF-03: Las fotografías WebP deben pesar menos de 300 KB."}
            )

    evidencia = Evidencia.objects.create(
        hoja_servicio=hoja,
        tipo_evidencia=tipo_evidencia,
        s3_object_key_uri=uri_final,
        hash_sha256_integridad=hash_final,
        peso_kb=peso_final,
        firmante_nombre=nombre_limpio,
        firmante_rut=rut_normalizado,
    )

    registrar_bitacora_inmutable(
        usuario=usuario,
        entidad_afectada="evidencias",
        id_registro_afectado=evidencia.pk,
        accion="SUBIR_EVIDENCIA",
        valor_nuevo={
            "id_hoja_servicio": hoja.pk,
            "tipo_evidencia": tipo_evidencia,
            "hash_sha256": hash_final,
            "peso_kb": peso_final,
        },
        motivo=f"Registro de evidencia {tipo_evidencia} en obra {hoja.obra.codigo_obra}",
        ip_origen=ip_origen,
    )
    return evidencia
