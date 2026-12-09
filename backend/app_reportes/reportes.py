"""CU-15 — Exportación de informes a XLSX y PDF.

Cada informe se construye como una lista de secciones (título, encabezados y
filas). El mismo conjunto de datos se renderiza a Excel (una hoja por sección)
o a PDF (una tabla por sección), evitando duplicar consultas y lógica.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
import re
from xml.sax.saxutils import escape

from django.db.models import Count, Q, Sum
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle

from app_cardex.models import DetalleInventario, InventarioFisico
from app_obras.models import Obra
from app_presupuestos.models import Pago
from app_terreno.models import HojaServicio

FORMATOS = ("xlsx", "pdf")

CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}

EXTENSIONES = {"xlsx": "xlsx", "pdf": "pdf"}

# S3 exige fechas con ceros a la izquierda (AAAA-MM-DD): `2026-1-1` no es válido.
PATRON_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _texto(valor, defecto: str = "—") -> str:
    """Normaliza un valor opcional a texto legible."""
    if valor is None:
        return defecto
    if isinstance(valor, str) and not valor.strip():
        return defecto
    return str(valor)


def _fecha(valor) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, datetime):
        return timezone.localtime(valor).strftime("%d-%m-%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d-%m-%Y")
    return str(valor)


def _decimal(valor) -> Decimal:
    if valor is None:
        return Decimal("0.00")
    return Decimal(str(valor))


def _entero(valor) -> int:
    return int(valor or 0)


@dataclass(frozen=True)
class FiltrosReporte:
    """Filtros comunes de los informes, ya validados y normalizados."""

    desde: date | None = None
    hasta: date | None = None
    obra: str | None = None
    estado: str | None = None
    cliente: str | None = None
    tipo: str | None = None
    articulo: str | None = None

    @classmethod
    def desde_query(cls, params) -> "FiltrosReporte":
        def leer_fecha(nombre: str) -> date | None:
            valor = (params.get(nombre) or "").strip()
            if not valor:
                return None
            if not PATRON_FECHA.match(valor):
                raise ValueError(
                    f"El parámetro '{nombre}' debe tener formato AAAA-MM-DD."
                )
            try:
                return datetime.strptime(valor, "%Y-%m-%d").date()
            except ValueError as exc:
                raise ValueError(
                    f"El parámetro '{nombre}' debe tener formato AAAA-MM-DD."
                ) from exc

        def leer_texto(nombre: str, *, mayusculas: bool = False) -> str | None:
            valor = (params.get(nombre) or "").strip()
            if not valor:
                return None
            return valor.upper() if mayusculas else valor

        return cls(
            desde=leer_fecha("desde"),
            hasta=leer_fecha("hasta"),
            obra=leer_texto("obra"),
            estado=leer_texto("estado", mayusculas=True),
            cliente=leer_texto("cliente"),
            tipo=leer_texto("tipo", mayusculas=True),
            articulo=leer_texto("articulo"),
        )


@dataclass(frozen=True)
class SeccionReporte:
    """Una tabla del informe: se convierte en hoja de Excel o tabla de PDF."""

    titulo: str
    encabezados: list[str]
    filas: list[list]


# --------------------------------------------------------------------------- #
# Informe operativo
# --------------------------------------------------------------------------- #
def _obras_queryset(filtros: FiltrosReporte):
    # El conteo de hojas usa el mismo rango de fechas que la sección de hojas
    # (fecha_inicio), para que ambas secciones no se contradigan con `desde`/`hasta`.
    filtro_hojas = Q()
    if filtros.desde:
        filtro_hojas &= Q(hojas_servicio__fecha_inicio__date__gte=filtros.desde)
    if filtros.hasta:
        filtro_hojas &= Q(hojas_servicio__fecha_inicio__date__lte=filtros.hasta)

    qs = (
        Obra.objects.select_related("cliente", "supervisor", "tecnico_responsable")
        .annotate(total_hojas=Count("hojas_servicio", filter=filtro_hojas))
        .order_by("-fecha_creacion", "-id_obra")
    )
    if filtros.desde:
        qs = qs.filter(fecha_creacion__gte=filtros.desde)
    if filtros.hasta:
        qs = qs.filter(fecha_creacion__lte=filtros.hasta)
    if filtros.obra:
        qs = qs.filter(codigo_obra__iexact=filtros.obra)
    if filtros.estado:
        qs = qs.filter(estado_actual=filtros.estado)
    if filtros.cliente:
        qs = qs.filter(
            Q(cliente__rut__iexact=filtros.cliente)
            | Q(cliente__razon_social__icontains=filtros.cliente)
        )
    return qs


def _seccion_obras(filtros: FiltrosReporte) -> SeccionReporte:
    encabezados = [
        "Código obra",
        "Proyecto",
        "Cliente",
        "Tipo de servicio",
        "Estado",
        "Supervisor",
        "Técnico responsable",
        "Fecha creación",
        "Presupuesto asignado",
        "Costo acumulado",
        "Hojas de servicio",
    ]
    filas = [
        [
            obra.codigo_obra,
            obra.nombre_proyecto,
            obra.cliente.razon_social,
            obra.get_tipo_servicio_display(),
            obra.get_estado_actual_display(),
            _texto(getattr(obra.supervisor, "nombre_completo", None)),
            _texto(getattr(obra.tecnico_responsable, "nombre_completo", None)),
            _fecha(obra.fecha_creacion),
            _decimal(obra.presupuesto_asignado),
            _decimal(obra.costo_acumulado_real),
            _entero(obra.total_hojas),
        ]
        for obra in _obras_queryset(filtros)
    ]
    return SeccionReporte("Obras", encabezados, filas)


def _seccion_hojas_servicio(filtros: FiltrosReporte) -> SeccionReporte:
    qs = HojaServicio.objects.select_related("obra", "tecnico").order_by(
        "-fecha_inicio", "-id_hoja_servicio"
    )
    if filtros.desde:
        qs = qs.filter(fecha_inicio__date__gte=filtros.desde)
    if filtros.hasta:
        qs = qs.filter(fecha_inicio__date__lte=filtros.hasta)
    if filtros.obra:
        qs = qs.filter(obra__codigo_obra__iexact=filtros.obra)
    if filtros.estado:
        qs = qs.filter(obra__estado_actual=filtros.estado)
    if filtros.cliente:
        qs = qs.filter(
            Q(obra__cliente__rut__iexact=filtros.cliente)
            | Q(obra__cliente__razon_social__icontains=filtros.cliente)
        )

    encabezados = [
        "Obra",
        "Técnico",
        "Inicio",
        "Término",
        "Horas hombre",
        "Sincronizada offline",
    ]
    filas = [
        [
            hoja.obra.codigo_obra,
            _texto(getattr(hoja.tecnico, "nombre_completo", None)),
            _fecha(hoja.fecha_inicio),
            _fecha(hoja.fecha_termino),
            _decimal(hoja.horas_hombre_registradas),
            "Sí" if hoja.sincronizado_offline else "No",
        ]
        for hoja in qs
    ]
    return SeccionReporte("Hojas de Servicio", encabezados, filas)


def generar_operativo(filtros: FiltrosReporte) -> list[SeccionReporte]:
    return [_seccion_obras(filtros), _seccion_hojas_servicio(filtros)]


# --------------------------------------------------------------------------- #
# Informe financiero
# --------------------------------------------------------------------------- #
def _pagos_queryset(filtros: FiltrosReporte):
    qs = Pago.objects.select_related("obra", "obra__cliente", "usuario_registro").order_by(
        "-fecha_pago", "-id_pago"
    )
    if filtros.desde:
        qs = qs.filter(fecha_pago__gte=filtros.desde)
    if filtros.hasta:
        qs = qs.filter(fecha_pago__lte=filtros.hasta)
    if filtros.tipo:
        qs = qs.filter(tipo_flujo=filtros.tipo)
    if filtros.cliente:
        qs = qs.filter(
            Q(obra__cliente__rut__iexact=filtros.cliente)
            | Q(obra__cliente__razon_social__icontains=filtros.cliente)
        )
    return qs


def _seccion_movimientos(filtros: FiltrosReporte) -> SeccionReporte:
    encabezados = [
        "Fecha",
        "Tipo",
        "Monto",
        "Medio de pago",
        "Obra",
        "Cliente",
        "Registrado por",
        "Comprobante",
    ]
    filas = [
        [
            _fecha(pago.fecha_pago),
            pago.get_tipo_flujo_display(),
            _decimal(pago.monto_pagado),
            pago.medio_pago,
            _texto(getattr(pago.obra, "codigo_obra", None)),
            _texto(getattr(getattr(pago.obra, "cliente", None), "razon_social", None)),
            _texto(getattr(pago.usuario_registro, "nombre_completo", None)),
            _texto(pago.comprobante_ref),
        ]
        for pago in _pagos_queryset(filtros)
    ]
    return SeccionReporte("Movimientos", encabezados, filas)


def _seccion_resumen_financiero(filtros: FiltrosReporte) -> SeccionReporte:
    qs = _pagos_queryset(filtros)
    ingresos = sum(
        (_decimal(monto) for monto in qs.filter(tipo_flujo="COBRO_CLIENTE").values_list("monto_pagado", flat=True)),
        Decimal("0.00"),
    )
    egresos = sum(
        (_decimal(monto) for monto in qs.filter(tipo_flujo="PAGO_PROVEEDOR").values_list("monto_pagado", flat=True)),
        Decimal("0.00"),
    )
    filas = [
        ["Total ingresos (cobros a cliente)", ingresos],
        ["Total egresos (pagos a proveedor)", egresos],
        ["Flujo neto", ingresos - egresos],
        ["Cantidad de movimientos", qs.count()],
    ]
    return SeccionReporte("Resumen", ["Concepto", "Valor"], filas)


def generar_financiero(filtros: FiltrosReporte) -> list[SeccionReporte]:
    return [_seccion_movimientos(filtros), _seccion_resumen_financiero(filtros)]


# --------------------------------------------------------------------------- #
# Informe de mermas
# --------------------------------------------------------------------------- #
def generar_rentabilidad(filtros: FiltrosReporte) -> list[SeccionReporte]:
    """Usa el costo operativo acumulado y presenta el cobro por separado."""
    obras = _obras_queryset(filtros)
    cobros = dict(
        Pago.objects.filter(tipo_flujo="COBRO_CLIENTE", obra_id__in=obras.order_by().values("pk"))
        .order_by().values("obra_id").annotate(total=Sum("monto_pagado"))
        .values_list("obra_id", "total")
    )
    encabezados = [
        "Código obra", "Proyecto", "Cliente", "Estado", "Presupuesto asignado",
        "Costo operativo registrado", "Margen estimado sobre presupuesto", "Cobros registrados",
    ]
    filas = [
        [
            obra.codigo_obra, obra.nombre_proyecto, obra.cliente.razon_social,
            obra.get_estado_actual_display(), obra.presupuesto_asignado, obra.costo_acumulado_real,
            obra.presupuesto_asignado - obra.costo_acumulado_real if obra.presupuesto_asignado else None,
            _decimal(cobros.get(obra.pk)),
        ]
        for obra in obras
    ]
    return [SeccionReporte("Rentabilidad", encabezados, filas)]


def _generar_informe_conteos(filtros: FiltrosReporte, *, cuadraturas: bool) -> list[SeccionReporte]:
    qs = (
        DetalleInventario.objects.select_related("inventario", "inventario__usuario_bodega", "articulo", "articulo__categoria")
        .order_by("-inventario__fecha_cierre", "articulo__codigo_sku")
    )
    if cuadraturas:
        qs = qs.filter(inventario__estado=InventarioFisico.FINALIZADO)
    else:
        qs = qs.exclude(diferencia_merma=0)
    if filtros.desde:
        qs = qs.filter(inventario__fecha_cierre__date__gte=filtros.desde)
    if filtros.hasta:
        qs = qs.filter(inventario__fecha_cierre__date__lte=filtros.hasta)
    if filtros.articulo:
        qs = qs.filter(articulo__codigo_sku__iexact=filtros.articulo)

    encabezados = [
        "Inventario",
        "Fecha cierre",
        "Usuario de bodega",
        "SKU",
        "Artículo",
        "Categoría",
        "Stock esperado",
        "Stock contado",
        "Diferencia",
        "Ajuste aplicado",
        "Movimiento de ajuste",
    ]
    filas = [
        [
            detalle.inventario_id,
            _fecha(detalle.inventario.fecha_cierre),
            _texto(getattr(detalle.inventario.usuario_bodega, "nombre_completo", None)),
            detalle.articulo.codigo_sku,
            detalle.articulo.nombre,
            _texto(getattr(detalle.articulo.categoria, "nombre", None)),
            _decimal(detalle.stock_sistema_esperado),
            _decimal(detalle.stock_fisico_contado),
            _decimal(detalle.diferencia_merma),
            "Sí" if detalle.ajuste_aplicado else "No",
            detalle.movimiento_ajuste_id,
        ]
        for detalle in qs
    ]
    return [SeccionReporte("Cuadraturas" if cuadraturas else "Mermas", encabezados, filas)]


def generar_mermas(filtros: FiltrosReporte) -> list[SeccionReporte]:
    return _generar_informe_conteos(filtros, cuadraturas=False)


def generar_cuadraturas(filtros: FiltrosReporte) -> list[SeccionReporte]:
    return _generar_informe_conteos(filtros, cuadraturas=True)


GENERADORES = {
    "operativo": generar_operativo,
    "financiero": generar_financiero,
    "mermas": generar_mermas,
    "cuadraturas": generar_cuadraturas,
    "rentabilidad": generar_rentabilidad,
}
TIPOS_REPORTE = tuple(GENERADORES)

TITULOS = {
    "operativo": "Informe operativo de obras y servicios",
    "financiero": "Informe financiero de movimientos de caja",
    "mermas": "Informe de mermas y ajustes de inventario",
    "cuadraturas": "Informe de cuadraturas físicas cerradas",
    "rentabilidad": "Informe de rentabilidad estimada por obra",
}


# --------------------------------------------------------------------------- #
# Renderers
# --------------------------------------------------------------------------- #
def _celda_excel(valor):
    """openpyxl no acepta Decimal: se normaliza a tipos nativos."""
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def _titulo_hoja(titulo: str) -> str:
    limpio = "".join(c for c in titulo if c not in r"[]:*?/\\").strip()
    return (limpio or "Hoja")[:31]


def _escribir_fila(hoja, fila) -> None:
    """Escribe una fila: Decimal con formato numérico y texto '=' como string.

    Un valor de BD que empieza con `=` no debe guardarse como fórmula de Excel
    (inyección de fórmulas); se fuerza el tipo texto.
    """
    hoja.append([_celda_excel(valor) for valor in fila])
    numero_fila = hoja.max_row
    for indice, valor in enumerate(fila, start=1):
        celda = hoja.cell(row=numero_fila, column=indice)
        if isinstance(valor, Decimal):
            celda.number_format = "#,##0.00"
        elif isinstance(valor, str) and valor.startswith("="):
            celda.data_type = "s"


def render_xlsx(titulo: str, secciones: list[SeccionReporte]) -> bytes:
    libro = Workbook()
    libro.remove(libro.active)
    negrita = Font(bold=True)

    for seccion in secciones:
        hoja = libro.create_sheet(_titulo_hoja(seccion.titulo))
        hoja.append([titulo])
        hoja["A1"].font = negrita
        hoja.append([f"Generado: {timezone.localtime().strftime('%d-%m-%Y %H:%M')}"])
        hoja.append([])

        hoja.append(seccion.encabezados)
        fila_encabezado = hoja.max_row
        for celda in hoja[fila_encabezado]:
            celda.font = negrita

        if seccion.filas:
            for fila in seccion.filas:
                _escribir_fila(hoja, fila)
        else:
            _escribir_fila(hoja, ["Sin registros en el período seleccionado."])

        for indice, encabezado in enumerate(seccion.encabezados, start=1):
            ancho = max(len(str(encabezado)), 12)
            hoja.column_dimensions[get_column_letter(indice)].width = min(ancho + 4, 44)
        hoja.freeze_panes = hoja.cell(row=fila_encabezado + 1, column=1)

    buffer = BytesIO()
    libro.save(buffer)
    return buffer.getvalue()


def _texto_celda(valor) -> str:
    """Escapa el texto para reportlab: los valores de BD no son markup."""
    return escape(str(valor))


def render_pdf(titulo: str, secciones: list[SeccionReporte]) -> bytes:
    buffer = BytesIO()
    documento = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=titulo,
    )
    estilos = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "TituloInforme", parent=estilos["Heading2"], fontSize=13, spaceAfter=2
    )
    estilo_meta = ParagraphStyle(
        "MetaInforme", parent=estilos["Normal"], fontSize=8, textColor=colors.grey
    )
    estilo_celda = ParagraphStyle(
        "CeldaInforme", parent=estilos["Normal"], fontSize=6.5, leading=8
    )
    estilo_cabecera = ParagraphStyle(
        "CabeceraInforme", parent=estilo_celda, fontName="Helvetica-Bold"
    )
    estilo_seccion = ParagraphStyle(
        "SeccionInforme", parent=estilos["Heading3"], fontSize=10, spaceBefore=8, spaceAfter=4
    )

    ancho_util = documento.width
    elementos = [
        Paragraph(titulo, estilo_titulo),
        Paragraph(
            f"Generado: {timezone.localtime().strftime('%d-%m-%Y %H:%M')}", estilo_meta
        ),
    ]

    for seccion in secciones:
        elementos.append(Paragraph(seccion.titulo, estilo_seccion))
        if not seccion.filas:
            elementos.append(
                Paragraph("Sin registros en el período seleccionado.", estilo_celda)
            )
            continue

        filas_tabla = [
            [Paragraph(_texto_celda(celda), estilo_cabecera) for celda in seccion.encabezados]
        ]
        for fila in seccion.filas:
            filas_tabla.append(
                [Paragraph(_texto_celda(celda), estilo_celda) for celda in fila]
            )

        columnas = len(seccion.encabezados)
        tabla = LongTable(
            filas_tabla,
            colWidths=[ancho_util / columnas] * columnas,
            repeatRows=1,
        )
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b4c6e7")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef2fa")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 2),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                    ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ]
            )
        )
        elementos.append(tabla)

    documento.build(elementos)
    return buffer.getvalue()


RENDERERS = {"xlsx": render_xlsx, "pdf": render_pdf}


def construir_informe(tipo: str, formato: str, filtros: FiltrosReporte) -> bytes:
    """Genera el binario del informe solicitado."""
    secciones = GENERADORES[tipo](filtros)
    return RENDERERS[formato](TITULOS[tipo], secciones)


def nombre_archivo(tipo: str, formato: str) -> str:
    marca = timezone.localdate().strftime("%Y%m%d")
    return f"reporte-{tipo}-{marca}.{EXTENSIONES[formato]}"
