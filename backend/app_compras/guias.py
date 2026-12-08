"""Conciliación de facturas con recepciones completas ya valorizadas."""

from collections import defaultdict
from decimal import Decimal


class GuiaYaFacturada(ValueError):
    """La guía ya fue conciliada con otra factura."""


class GuiasSinConfiguracion(RuntimeError):
    """La base de datos todavía no permite registrar guías."""


def conciliacion_habilitada(cursor):
    cursor.execute("SELECT 1 WHERE to_regclass('facturas_guias_compra') IS NOT NULL")
    return cursor.fetchone() is not None


def _valores_por_articulo(lineas):
    valores = {}
    for linea in lineas:
        id_articulo = linea["id_articulo"]
        cantidad, valor = valores.get(id_articulo, (Decimal("0"), Decimal("0")))
        valores[id_articulo] = (
            cantidad + linea["cantidad"],
            valor + linea["cantidad"] * linea["costo_unitario_tasado"],
        )
    return valores


def _cantidades_por_guia(lineas):
    cantidades = defaultdict(Decimal)
    for linea in lineas:
        cantidades[linea["id_documento_compra"], linea["id_articulo"]] += linea["cantidad"]
    return cantidades


def _validar_guias(cursor, ids_guias, id_proveedor, lineas_factura):
    # Serializa las conciliaciones y permite la KEY SHARE de Cardex al revertir un ingreso.
    cursor.execute(
        """
        SELECT id_documento_compra
        FROM documentos_compra
        WHERE id_documento_compra = ANY(%s) AND tipo_doc = 'GUIA_DESPACHO'
          AND id_proveedor = %s AND estado_documento = 'CONFIRMADO'
        ORDER BY id_documento_compra FOR NO KEY UPDATE
        """,
        (ids_guias, id_proveedor),
    )
    if len(cursor.fetchall()) != len(ids_guias):
        raise ValueError("Las guías deben existir, estar confirmadas y corresponder al proveedor.")
    cursor.execute(
        """
        SELECT id_guia
        FROM facturas_guias_compra
        WHERE id_guia = ANY(%s) AND conciliada_en IS NOT NULL
        LIMIT 1
        """,
        (ids_guias,),
    )
    facturada = cursor.fetchone()
    if facturada:
        raise GuiaYaFacturada(f"La guía {facturada['id_guia']} ya está conciliada con otra factura.")

    cursor.execute(
        """
        SELECT id_documento_compra, id_articulo, cantidad, costo_unitario_tasado
        FROM lineas_compra
        WHERE id_documento_compra = ANY(%s)
        """,
        (ids_guias,),
    )
    lineas_guias = cursor.fetchall()
    if {linea["id_documento_compra"] for linea in lineas_guias} != set(ids_guias):
        raise ValueError("La conciliación requiere que todas las guías tengan líneas.")
    if _valores_por_articulo(lineas_guias) != _valores_por_articulo(lineas_factura):
        raise ValueError(
            "La factura debe cubrir las guías completas, con iguales cantidades y costo efectivo por artículo."
        )
    return lineas_guias


def asociar_guias(cursor, id_factura, id_proveedor, ids_guias, lineas_factura):
    _validar_guias(cursor, ids_guias, id_proveedor, lineas_factura)
    cursor.executemany(
        "INSERT INTO facturas_guias_compra (id_factura, id_guia) VALUES (%s, %s)",
        [(id_factura, id_guia) for id_guia in ids_guias],
    )


def conciliar_factura(cursor, id_factura, id_proveedor, lineas_factura):
    if not conciliacion_habilitada(cursor):
        return []
    cursor.execute(
        "SELECT id_guia FROM facturas_guias_compra WHERE id_factura = %s ORDER BY id_guia",
        (id_factura,),
    )
    ids_guias = [fila["id_guia"] for fila in cursor.fetchall()]
    if not ids_guias:
        return []

    lineas_guias = _validar_guias(cursor, ids_guias, id_proveedor, lineas_factura)
    # Cardex toma este mismo bloqueo al resolver una reversa del ingreso.
    cursor.execute(
        """
        SELECT id_movimiento, id_documento_compra, id_articulo, cantidad
        FROM movimientos_cardex
        WHERE id_documento_compra = ANY(%s) AND tipo_movimiento = 'INGRESO'
        ORDER BY id_movimiento FOR UPDATE
        """,
        (ids_guias,),
    )
    ingresos = cursor.fetchall()
    if _cantidades_por_guia(ingresos) != _cantidades_por_guia(lineas_guias):
        raise ValueError("Las guías no cuentan con ingresos de Cardex por todas sus cantidades.")

    cursor.execute(
        """
        SELECT 1 FROM reversas_cardex
        WHERE id_movimiento_orig = ANY(%s) AND estado_reversa = 'APROBADA'
        LIMIT 1
        """,
        ([ingreso["id_movimiento"] for ingreso in ingresos],),
    )
    if cursor.fetchone():
        raise ValueError("Las guías contienen ingresos de Cardex que ya fueron revertidos.")

    cursor.execute(
        "UPDATE facturas_guias_compra SET conciliada_en = clock_timestamp() WHERE id_factura = %s",
        (id_factura,),
    )
    return ids_guias
