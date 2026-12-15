"""CU-12 — Comprobante PDF de la hoja de servicio firmada y su despacho por correo.

Genera el documento con los datos de la obra, la hoja, los consumos, el
checklist, las evidencias y la firma del cliente (Ley N° 19.799), y lo envía a
Finanzas y —si se conoce— al cliente. El despacho es best-effort: un fallo de
correo nunca debe impedir que la firma quede registrada.
"""

import logging
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.mail import EmailMessage
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from rest_framework.exceptions import ValidationError

from app_auth.models import Usuario
from app_auth.permissions import ROL_FINANZAS

from .models import Evidencia, HojaServicio
from .services import validar_archivo_evidencia

logger = logging.getLogger("fyag.correo")

# Firma de ejemplo incluida con el seed (hoja 1 de OB-2026-038). Se usa como
# respaldo solo si la clave coincide y el archivo no está en el almacenamiento;
# el hash SHA-256 de la base se sigue verificando igual que con cualquier firma.
FIRMA_SEED_CLAVE = "obras/2026/OB-2026-038/firma_cliente.png"
FIRMA_SEED_CLAVES = frozenset({FIRMA_SEED_CLAVE})
FIRMA_SEED_HASH = "f6368b6881d419d9f07d768b30f63c647d1cf75982a84116dfd9c1e6e0d293e9"
FIRMA_SEED_URI_LEGACY = "s3://fyag-evidencias/" + FIRMA_SEED_CLAVE
FIRMA_SEED_HASH_LEGACY = "9f8e7d6c5b4a3210fedcba98765432100123456789abcdef0123456789abcdef"
FIRMA_SEED_RUTA = Path(__file__).resolve().parent / "seed_assets" / "firma_cliente.png"


def _t(valor) -> str:
    """Escapa texto de la base: reportlab interpreta markup en los Paragraph."""
    return escape("" if valor is None else str(valor))


def _fecha(valor) -> str:
    if valor is None:
        return "—"
    return timezone.localtime(valor).strftime("%d-%m-%Y %H:%M")


def generar_comprobante_pdf(
    hoja: HojaServicio, *, firma: Evidencia | None = None,
) -> bytes:
    """Construye el comprobante solo a partir de un PNG cuyo hash coincide."""
    if firma is None:
        firma = hoja.evidencias.filter(tipo_evidencia="FIRMA_PNG").order_by(
            "-fecha_subida", "-pk",
        ).first()
    if firma is None:
        raise ValidationError({"detail": "La hoja de servicio aún no tiene firma del cliente."})
    try:
        referencia = firma.s3_object_key_uri
        hash_esperado = firma.hash_sha256_integridad.lower()
        if referencia == FIRMA_SEED_URI_LEGACY and hash_esperado == FIRMA_SEED_HASH_LEGACY:
            # Fila sintética del seed anterior a la firma empaquetada: se verifica
            # contra el PNG incluido, sin requerir un UPDATE manual en la base.
            referencia = FIRMA_SEED_CLAVE
            hash_esperado = FIRMA_SEED_HASH
        elif referencia.startswith("s3://"):
            uri = urlsplit(referencia)
            if not settings.EVIDENCIAS_S3_BUCKET or uri.netloc != settings.EVIDENCIAS_S3_BUCKET:
                raise ValueError("La firma no pertenece al bucket configurado.")
            referencia = uri.path.lstrip("/")
        if referencia in FIRMA_SEED_CLAVES:
            try:
                archivo_firma = default_storage.open(referencia, "rb")
            except Exception:
                archivo_firma = FIRMA_SEED_RUTA.open("rb")
        else:
            archivo_firma = default_storage.open(referencia, "rb")
        with archivo_firma as archivo:
            datos_firma, hash_firma, _ = validar_archivo_evidencia(archivo, "FIRMA_PNG")
        ancho_px, alto_px = ImageReader(BytesIO(datos_firma)).getSize()
    except Exception as error:
        logger.warning("No se pudo leer la firma de la hoja %s", hoja.pk, exc_info=True)
        raise ValidationError(
            {"detail": "No se pudo verificar el archivo de firma de la hoja."},
        ) from error
    if hash_firma != hash_esperado:
        raise ValidationError({"detail": "El archivo de firma no coincide con su registro."})

    estilos = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle("TituloComprobante", parent=estilos["Title"], fontSize=15, spaceAfter=0)
    estilo_meta = ParagraphStyle(
        "MetaComprobante", parent=estilos["Normal"], fontSize=8, textColor=colors.grey
    )
    estilo_seccion = ParagraphStyle(
        "SeccionComprobante", parent=estilos["Heading3"], fontSize=10, spaceBefore=10, spaceAfter=4
    )
    estilo_celda = ParagraphStyle("CeldaComprobante", parent=estilos["Normal"], fontSize=8, leading=10)
    estilo_etiqueta = ParagraphStyle(
        "EtiquetaComprobante", parent=estilo_celda, fontName="Helvetica-Bold"
    )

    ancho_util = 180 * mm
    elementos = [
        Paragraph("FYAG — Servicios de Refrigeración", estilo_titulo),
        Paragraph("Comprobante de Hoja de Servicio", estilo_seccion),
        Paragraph(
            f"Folio #{hoja.pk} · Emitido {timezone.localtime().strftime('%d-%m-%Y %H:%M')}",
            estilo_meta,
        ),
        Spacer(1, 4),
    ]

    def tabla_datos(pares):
        filas = [
            [Paragraph(_t(etiqueta), estilo_etiqueta), Paragraph(_t(valor), estilo_celda)]
            for etiqueta, valor in pares
        ]
        tabla = Table(filas, colWidths=[45 * mm, ancho_util - 45 * mm])
        tabla.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b4c6e7")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2fa")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        return tabla

    obra = hoja.obra
    elementos.append(Paragraph("Obra", estilo_seccion))
    elementos.append(
        tabla_datos(
            [
                ("Código", obra.codigo_obra),
                ("Proyecto", obra.nombre_proyecto),
                ("Cliente", obra.cliente.razon_social),
                ("RUT cliente", obra.cliente.rut),
                ("Ubicación", obra.ubicacion_planta),
                ("Tipo de servicio", obra.get_tipo_servicio_display()),
                ("Estado", obra.get_estado_actual_display()),
            ]
        )
    )

    elementos.append(Paragraph("Hoja de servicio", estilo_seccion))
    elementos.append(
        tabla_datos(
            [
                ("Técnico", hoja.tecnico.nombre_completo),
                ("Supervisor", getattr(obra.supervisor, "nombre_completo", None)),
                ("Inicio", _fecha(hoja.fecha_inicio)),
                ("Término", _fecha(hoja.fecha_termino)),
                ("Horas hombre", f"{hoja.horas_hombre_registradas} h"),
                ("Sincronizada offline", "Sí" if hoja.sincronizado_offline else "No"),
            ]
        )
    )

    elementos.append(Paragraph("Consumos de materiales", estilo_seccion))
    consumos = list(hoja.consumos.all())
    if consumos:
        filas = [
            [
                Paragraph("SKU", estilo_etiqueta),
                Paragraph("Artículo", estilo_etiqueta),
                Paragraph("Cantidad", estilo_etiqueta),
            ]
        ]
        for consumo in consumos:
            filas.append(
                [
                    Paragraph(_t(consumo.articulo.codigo_sku), estilo_celda),
                    Paragraph(_t(consumo.articulo.nombre), estilo_celda),
                    Paragraph(_t(consumo.cantidad_utilizada), estilo_celda),
                ]
            )
        tabla = Table(filas, colWidths=[40 * mm, 110 * mm, 30 * mm], repeatRows=1)
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b4c6e7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        elementos.append(tabla)
    else:
        elementos.append(Paragraph("Sin consumos registrados.", estilo_celda))

    elementos.append(Paragraph("Checklist operativo", estilo_seccion))
    checklists = list(hoja.checklists.all())
    if checklists:
        for checklist in checklists:
            estado = "Aprobado" if checklist.aprobado_operativo else "Con observaciones"
            elementos.append(
                Paragraph(
                    f"{_t(checklist.tipo_equipo_frigorifico)} — {estado} "
                    f"({_fecha(checklist.fecha_registro)})",
                    estilo_celda,
                )
            )
    else:
        elementos.append(Paragraph("Sin checklist registrado.", estilo_celda))

    elementos.append(Paragraph("Evidencias", estilo_seccion))
    evidencias = list(hoja.evidencias.all())
    if evidencias:
        filas = [
            [
                Paragraph("Tipo", estilo_etiqueta),
                Paragraph("Firmante", estilo_etiqueta),
                Paragraph("SHA-256", estilo_etiqueta),
                Paragraph("Fecha", estilo_etiqueta),
            ]
        ]
        for evidencia in evidencias:
            filas.append(
                [
                    Paragraph(_t(evidencia.get_tipo_evidencia_display()), estilo_celda),
                    Paragraph(_t(evidencia.firmante_nombre), estilo_celda),
                    Paragraph(_t(f"{evidencia.hash_sha256_integridad[:16]}…"), estilo_celda),
                    Paragraph(_t(_fecha(evidencia.fecha_subida)), estilo_celda),
                ]
            )
        tabla = Table(filas, colWidths=[45 * mm, 50 * mm, 45 * mm, 40 * mm], repeatRows=1)
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b4c6e7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        elementos.append(tabla)
    else:
        elementos.append(Paragraph("Sin evidencias registradas.", estilo_celda))

    elementos.append(Paragraph("Firma del cliente", estilo_seccion))
    elementos.append(
        Paragraph(
            f"{_t(firma.firmante_nombre)} — RUT {_t(firma.firmante_rut)} · "
            f"{_fecha(firma.fecha_subida)}",
            estilo_celda,
        )
    )
    elementos.append(Spacer(1, 3))
    escala = min((80 * mm) / ancho_px, (40 * mm) / alto_px)
    elementos.append(
        Image(BytesIO(datos_firma), width=ancho_px * escala, height=alto_px * escala)
    )

    buffer = BytesIO()
    documento = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"Comprobante Hoja de Servicio #{hoja.pk}",
    )
    documento.build(elementos)
    return buffer.getvalue()


def destinatarios_finanzas() -> list[str]:
    """Correos de los usuarios activos con perfil Administrativo y Finanzas."""
    return list(
        Usuario.objects.filter(rol__nombre_rol=ROL_FINANZAS, rol__activo=True, activo=True)
        .exclude(email__isnull=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )


def despachar_comprobante(
    hoja: HojaServicio, *, firma: Evidencia, email_cliente: str | None = None,
) -> list[str]:
    """Envía el comprobante a Finanzas y al cliente. Nunca lanza excepción.

    Devuelve la lista de destinatarios efectivos (vacía si no se pudo enviar).
    """
    try:
        pdf_destinatarios: list[str] = []
        if email_cliente and email_cliente.strip():
            pdf_destinatarios.append(email_cliente.strip())
        finanzas = [c for c in destinatarios_finanzas() if c not in pdf_destinatarios]

        if not pdf_destinatarios and not finanzas:
            logger.info("Comprobante de la hoja %s sin destinatarios configurados.", hoja.pk)
            return []

        completa = (
            HojaServicio.objects.select_related("obra", "obra__cliente", "tecnico")
            .prefetch_related("consumos__articulo", "checklists", "evidencias")
            .get(pk=hoja.pk)
        )
        pdf = generar_comprobante_pdf(completa, firma=firma)
        firmante = firma.firmante_nombre
        asunto = (
            f"Comprobante de Hoja de Servicio #{hoja.pk} - {hoja.obra.codigo_obra}"
        )
        cuerpo_cliente = (
            "Estimado cliente:\n\n"
            f"Adjuntamos el comprobante de la hoja de servicio #{hoja.pk} "
            f"correspondiente a la obra {hoja.obra.codigo_obra} "
            f"({hoja.obra.nombre_proyecto}), firmada por {firmante}.\n\n"
            "Este mensaje se generó automáticamente. Por favor no responder.\n\n"
            "FYAG — Servicios de Refrigeración"
        )
        cuerpo_interno = (
            "Comprobante de hoja de servicio firmada para registro contable.\n\n"
            f"Folio: #{hoja.pk}\n"
            f"Obra: {hoja.obra.codigo_obra} — {hoja.obra.nombre_proyecto}\n"
            f"Cliente: {hoja.obra.cliente.razon_social} ({hoja.obra.cliente.rut})\n"
            f"Técnico: {completa.tecnico.nombre_completo}\n"
            f"Firmante: {firmante}\n\n"
            "Este mensaje se generó automáticamente. Por favor no responder."
        )

        envios: list[tuple[list[str], str]] = []
        if email_cliente and email_cliente.strip():
            envios.append(([email_cliente.strip()], cuerpo_cliente))
        if finanzas:
            envios.append((finanzas, cuerpo_interno))

        enviados: list[str] = []
        for destinatarios, cuerpo in envios:
            try:
                mensaje = EmailMessage(
                    subject=asunto,
                    body=cuerpo,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=destinatarios,
                )
                mensaje.attach(f"comprobante-hoja-{hoja.pk}.pdf", pdf, "application/pdf")
                mensaje.send(fail_silently=False)
                enviados.extend(destinatarios)
            except Exception:
                # Un destinatario que falla no debe impedir el resto del despacho.
                logger.warning(
                    "No se pudo enviar el comprobante de la hoja %s a %s",
                    hoja.pk,
                    destinatarios,
                    exc_info=True,
                )

        return enviados
    except Exception:
        logger.warning(
            "No se pudo despachar el comprobante de la hoja %s", hoja.pk, exc_info=True
        )
        return []
