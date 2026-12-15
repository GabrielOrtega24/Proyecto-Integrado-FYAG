from decimal import Decimal, ROUND_HALF_UP

from django.db import connection, transaction
from psycopg.rows import dict_row

from .descuentos import calcular_neto_compra, calcular_subtotal_linea
from .guias import asociar_guias, conciliacion_habilitada


PESOS = Decimal("0.01")
LIMITE_IMPORTE = Decimal("999999999999.99")
LIMITE_COSTO = Decimal("9999999999.99")
IVA_COMPRA_AFECTA = Decimal("0.19")
TIPOS_COMPRA_AFECTA = ("FACTURA", "BOLETA", "GUIA_DESPACHO")


def _pesos_decimales(importe):
    return importe.quantize(PESOS, rounding=ROUND_HALF_UP)


# Valora una compra afecta y distribuye los descuentos del documento entre sus líneas.
def calcular_compra_afecta(datos):
    lineas = []
    subtotal = Decimal("0")
    neto = Decimal("0")
    for linea in datos["lineas"]:
        descuentos = (linea["desc_1_pct"], linea["desc_2_pct"], linea["desc_3_pct"])
        subtotal_linea = _pesos_decimales(
            calcular_subtotal_linea(
                linea["cantidad"], linea["precio_unitario_lista"], descuentos
            )
        )
        subtotal += subtotal_linea
        neto_acumulado = _pesos_decimales(
            calcular_neto_compra(
                (subtotal,),
                descuento_general_pct=datos["descuento_general_pct"],
                descuento_pronto_pago_pct=datos["desc_pronto_pago_pct"],
            )
        )
        costo_unitario = _pesos_decimales((neto_acumulado - neto) / linea["cantidad"])
        if costo_unitario > LIMITE_COSTO:
            raise ValueError("El costo unitario excede la precisión admitida.")
        neto = neto_acumulado
        lineas.append({
            **linea,
            "subtotal_linea": subtotal_linea,
            "costo_unitario_tasado": costo_unitario,
        })

    iva = _pesos_decimales(neto * IVA_COMPRA_AFECTA)
    total = neto + iva
    if subtotal > LIMITE_IMPORTE or total > LIMITE_IMPORTE:
        raise ValueError("El importe del documento excede el máximo admitido.")

    return {
        **datos,
        "lineas": lineas,
        "subtotal_neto": subtotal,
        "monto_neto_final": neto,
        "monto_iva_total": iva,
        "monto_total": total,
    }


# Comprueba que el esquema delega el historial de precios a la confirmación.
def confirmacion_habilitada():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM pg_attribute
                WHERE attrelid = 'historial_precios_compra'::regclass
                  AND attname = 'provisional' AND NOT attisdropped
            ) AND NOT EXISTS (
                SELECT 1 FROM pg_trigger
                WHERE tgrelid = 'lineas_compra'::regclass
                  AND tgname = 'trg_registrar_historial_precio'
                  AND tgenabled <> 'D'
            )
            """
        )
        return cursor.fetchone()[0]


# Guarda la compra y sus líneas en borrador, usando los totales calculados.
@transaction.atomic
def guardar_compra(datos, id_usuario, *, id_documento=None, solo_propias=False):
    ids = {linea["id_articulo"] for linea in datos["lineas"]}
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT razon_social FROM proveedores WHERE id_proveedor = %s AND activo",
            (datos["id_proveedor"],),
        )
        proveedor = cursor.fetchone()
        if proveedor is None:
            raise ValueError("El proveedor debe existir y estar activo.")

        cursor.execute(
            "SELECT id_articulo FROM articulos WHERE id_articulo = ANY(%s) AND activo",
            (sorted(ids),),
        )
        if {fila[0] for fila in cursor.fetchall()} != ids:
            raise ValueError("Todos los artículos deben existir y estar activos.")

        if id_documento is None:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, id_usuario_creador, tipo_doc, folio_documento,
                    fecha_emision, fecha_vencimiento, subtotal_neto, descuento_general_pct,
                    desc_pronto_pago_pct, monto_neto_final, monto_iva_total, monto_total
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id_documento_compra
                """,
                (
                    datos["id_proveedor"], id_usuario, datos["tipo_doc"], datos["folio_documento"],
                    datos["fecha_emision"], datos.get("fecha_vencimiento"),
                    datos["subtotal_neto"], datos["descuento_general_pct"],
                    datos["desc_pronto_pago_pct"], datos["monto_neto_final"],
                    datos["monto_iva_total"], datos["monto_total"],
                ),
            )
            id_documento = cursor.fetchone()[0]
        else:
            cursor.execute(
                """SELECT tipo_doc, estado_documento, id_usuario_creador FROM documentos_compra
                   WHERE id_documento_compra = %s AND tipo_doc IN ('FACTURA', 'BOLETA', 'GUIA_DESPACHO') FOR UPDATE""",
                (id_documento,),
            )
            actual = cursor.fetchone()
            if not actual or (solo_propias and actual[2] != id_usuario):
                raise LookupError("No se encontró el documento.")
            if actual[1] != "BORRADOR" or actual[0] != datos["tipo_doc"]:
                raise ValueError("Solo se puede editar un borrador y debe conservar su tipo.")
            if conciliacion_habilitada(cursor):
                cursor.execute("DELETE FROM facturas_guias_compra WHERE id_factura = %s", (id_documento,))
            cursor.execute("DELETE FROM lineas_compra WHERE id_documento_compra = %s", (id_documento,))
            cursor.execute(
                """UPDATE documentos_compra SET id_proveedor=%s, folio_documento=%s,
                   fecha_emision=%s, fecha_vencimiento=%s, subtotal_neto=%s, descuento_general_pct=%s,
                   desc_pronto_pago_pct=%s, monto_neto_final=%s, monto_iva_total=%s, monto_total=%s
                   WHERE id_documento_compra=%s""",
                (datos["id_proveedor"], datos["folio_documento"], datos["fecha_emision"],
                 datos.get("fecha_vencimiento"), datos["subtotal_neto"], datos["descuento_general_pct"],
                 datos["desc_pronto_pago_pct"], datos["monto_neto_final"], datos["monto_iva_total"],
                 datos["monto_total"], id_documento),
            )
        cursor.executemany(
            """
            INSERT INTO lineas_compra (
                id_documento_compra, id_articulo, cantidad, precio_unitario_lista,
                desc_1_pct, desc_2_pct, desc_3_pct, costo_unitario_tasado, subtotal_linea
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    id_documento, linea["id_articulo"], linea["cantidad"],
                    linea["precio_unitario_lista"], linea["desc_1_pct"],
                    linea["desc_2_pct"], linea["desc_3_pct"],
                    linea["costo_unitario_tasado"], linea["subtotal_linea"],
                )
                for linea in datos["lineas"]
            ],
        )
        if ids_guias := datos.get("ids_guias"):
            with connection.connection.cursor(row_factory=dict_row) as cursor_guias:
                asociar_guias(
                    cursor_guias, id_documento, datos["id_proveedor"],
                    ids_guias, datos["lineas"],
                )

    resultado = {
        **datos,
        "id_documento_compra": id_documento,
        "proveedor": proveedor[0],
        "estado_documento": "BORRADOR",
    }
    if ids_guias:
        resultado["ids_guias"] = sorted(ids_guias)
    return resultado
