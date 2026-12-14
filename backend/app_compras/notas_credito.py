from decimal import Decimal, ROUND_HALF_UP

from psycopg.rows import dict_row

from .borradores import IVA_COMPRA_AFECTA


CENTAVOS = Decimal("0.01")
LIMITE_COSTO = Decimal("9999999999.99")
LIMITE_TOTAL = Decimal("999999999999.99")


def esquema_notas_credito_habilitado(cursor):
    cursor.execute("SELECT to_regclass('devoluciones_nota_credito') IS NOT NULL")
    return cursor.fetchone()[0]


def _comprobar_finanzas(cursor, id_usuario):
    cursor.execute(
        """
        SELECT 1 FROM usuarios AS u JOIN roles AS r USING (id_rol)
        WHERE u.id_usuario = %s AND u.activo AND r.activo
          AND r.nombre_rol IN ('Administrador General', 'Administrativo y Finanzas')
        """,
        (id_usuario,),
    )
    if cursor.fetchone() is None:
        raise PermissionError("Solo Administración y Finanzas pueden gestionar notas de crédito.")


def _factura_confirmada(cursor, id_factura):
    # La retención no bloquea las referencias FK que adquiere una reversa operativa.
    cursor.execute(
        """
        SELECT id_documento_compra, id_proveedor, fecha_emision, monto_iva_total
        FROM documentos_compra
        WHERE id_documento_compra = %s AND tipo_doc = 'FACTURA'
          AND estado_documento = 'CONFIRMADO'
        FOR NO KEY UPDATE
        """,
        (id_factura,),
    )
    factura = cursor.fetchone()
    if factura is None:
        raise ValueError("La nota debe referenciar una factura confirmada.")
    return factura


def _lineas_factura(cursor, id_factura):
    cursor.execute(
        """
        SELECT l.id_linea_compra AS id_linea_factura, l.id_articulo, l.cantidad,
               l.precio_unitario_lista, l.costo_unitario_tasado,
               a.nombre AS articulo, i.id_movimiento AS id_movimiento_ingreso,
               EXISTS (
                   SELECT 1
                   FROM documentos_compra AS n
                   JOIN lineas_compra AS lc USING (id_documento_compra)
                   LEFT JOIN devoluciones_nota_credito AS d ON d.id_linea_credito = lc.id_linea_compra
                   WHERE (n.id_documento_referencia = f.id_documento_compra
                          OR (n.id_documento_referencia IS NULL AND n.id_proveedor = f.id_proveedor))
                     AND n.tipo_doc = 'NOTA_CREDITO'
                     AND n.estado_documento = 'CONFIRMADO' AND lc.id_articulo = l.id_articulo
                     AND d.id_movimiento_reversa IS NULL
               ) AS devolucion_historica_ambigua
        FROM lineas_compra AS l
        JOIN documentos_compra AS f USING (id_documento_compra)
        JOIN articulos AS a USING (id_articulo)
        LEFT JOIN ingresos_linea_compra AS i ON i.id_linea_compra = l.id_linea_compra
        WHERE l.id_documento_compra = %s
        ORDER BY l.id_linea_compra
        """,
        (id_factura,),
    )
    return {fila["id_linea_factura"]: fila for fila in cursor.fetchall()}


def _validar_linea(origen, cantidad):
    if origen is None or origen["id_movimiento_ingreso"] is None:
        raise ValueError("La línea indicada no pertenece a la factura o carece de un ingreso trazable.")
    if origen["devolucion_historica_ambigua"]:
        raise ValueError("La línea tiene una devolución histórica que requiere regularizar su trazabilidad.")
    if cantidad > origen["cantidad"]:
        raise ValueError("La devolución supera la cantidad de la línea original.")
    if not origen["costo_unitario_tasado"].is_finite():
        raise ValueError("El costo unitario original debe ser finito.")


def _cantidad_devuelta(cursor, origen):
    cursor.execute(
        """
        SELECT COALESCE((
            SELECT sum(l.cantidad)
            FROM devoluciones_nota_credito AS d
            JOIN lineas_compra AS l ON l.id_linea_compra = d.id_linea_credito
            WHERE d.id_linea_factura = %s AND d.id_movimiento_reversa IS NOT NULL
        ), 0) + COALESCE((
            SELECT sum(abs(m.cantidad))
            FROM reversas_cardex AS r
            JOIN movimientos_cardex AS m ON m.id_movimiento = r.id_movimiento_comp
            WHERE r.id_movimiento_orig = %s AND r.estado_reversa = 'APROBADA'
        ), 0) AS cantidad
        """,
        (origen["id_linea_factura"], origen["id_movimiento_ingreso"]),
    )
    return cursor.fetchone()["cantidad"]


def lineas_devolvibles(conexion, id_factura):
    with conexion.transaction(), conexion.cursor(row_factory=dict_row) as cursor:
        _factura_confirmada(cursor, id_factura)
        lineas = _lineas_factura(cursor, id_factura)
        resultado = []
        for linea in lineas.values():
            if linea["id_movimiento_ingreso"] is not None and not linea["devolucion_historica_ambigua"]:
                saldo = linea["cantidad"] - _cantidad_devuelta(cursor, linea)
                if saldo > 0:
                    resultado.append({**linea, "saldo_devolvible": saldo})
        return resultado


def _calcular_total_nota(neto, factura):
    tasa = IVA_COMPRA_AFECTA if factura["monto_iva_total"] > 0 else Decimal("0")
    iva = (neto * tasa).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    total = neto + iva
    if total > LIMITE_TOTAL:
        raise ValueError("El total de la devolución supera la precisión admitida.")
    return iva, total


def crear_nota_credito(conexion, datos, id_usuario, *, id_nota=None):
    with conexion.transaction(), conexion.cursor(row_factory=dict_row) as cursor:
        _comprobar_finanzas(cursor, id_usuario)
        factura = _factura_confirmada(cursor, datos["id_factura"])
        if datos["fecha_emision"] < factura["fecha_emision"]:
            raise ValueError("La fecha de la nota no puede ser anterior a la factura.")
        originales = _lineas_factura(cursor, datos["id_factura"])
        lineas = []
        neto = Decimal("0.00")
        for entrada in datos["lineas"]:
            origen = originales.get(entrada["id_linea_factura"])
            cantidad = entrada["cantidad"]
            _validar_linea(origen, cantidad)
            if cantidad + _cantidad_devuelta(cursor, origen) > origen["cantidad"]:
                raise ValueError("La devolución supera el saldo de la línea original.")
            importe = (cantidad * origen["costo_unitario_tasado"]).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
            neto += importe
            lineas.append((origen, cantidad, importe))

        iva, total = _calcular_total_nota(neto, factura)

        if id_nota is None:
            cursor.execute(
                """
                INSERT INTO documentos_compra (
                    id_proveedor, id_usuario_creador, id_documento_referencia, tipo_doc,
                    folio_documento, fecha_emision, subtotal_neto, monto_neto_final,
                    monto_iva_total, monto_total, estado_pago, observaciones
                ) VALUES (%s, %s, %s, 'NOTA_CREDITO', %s, %s, %s, %s, %s, %s, 'ANULADO', %s)
                RETURNING id_documento_compra, estado_documento, monto_neto_final,
                          monto_iva_total, monto_total
                """,
                (
                    factura["id_proveedor"], id_usuario, datos["id_factura"], datos["folio_documento"],
                    datos["fecha_emision"], neto, neto, iva, total, datos["motivo"],
                ),
            )
            nota = cursor.fetchone()
        else:
            cursor.execute(
                "SELECT estado_documento FROM documentos_compra WHERE id_documento_compra=%s AND tipo_doc='NOTA_CREDITO' FOR UPDATE",
                (id_nota,),
            )
            actual = cursor.fetchone()
            if not actual:
                raise LookupError("No se encontró la nota de crédito.")
            if actual["estado_documento"] != "BORRADOR":
                raise ValueError("Solo se puede editar una nota de crédito en borrador.")
            cursor.execute(
                """DELETE FROM devoluciones_nota_credito USING lineas_compra
                   WHERE id_linea_credito=id_linea_compra AND id_documento_compra=%s""", (id_nota,),
            )
            cursor.execute("DELETE FROM lineas_compra WHERE id_documento_compra=%s", (id_nota,))
            cursor.execute(
                """UPDATE documentos_compra SET id_proveedor=%s, id_documento_referencia=%s,
                   folio_documento=%s, fecha_emision=%s, subtotal_neto=%s, monto_neto_final=%s,
                   monto_iva_total=%s, monto_total=%s, observaciones=%s WHERE id_documento_compra=%s
                   RETURNING id_documento_compra, estado_documento, monto_neto_final, monto_iva_total, monto_total""",
                (factura["id_proveedor"], datos["id_factura"], datos["folio_documento"],
                 datos["fecha_emision"], neto, neto, iva, total, datos["motivo"], id_nota),
            )
            nota = cursor.fetchone()
        for origen, cantidad, importe in lineas:
            cursor.execute(
                """
                INSERT INTO lineas_compra (
                    id_documento_compra, id_articulo, cantidad, precio_unitario_lista,
                    costo_unitario_tasado, subtotal_linea
                ) VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id_linea_compra
                """,
                (
                    nota["id_documento_compra"], origen["id_articulo"], cantidad,
                    origen["precio_unitario_lista"], origen["costo_unitario_tasado"], importe,
                ),
            )
            id_linea_credito = cursor.fetchone()["id_linea_compra"]
            cursor.execute(
                """
                INSERT INTO devoluciones_nota_credito (id_linea_credito, id_linea_factura)
                VALUES (%s, %s)
                """,
                (id_linea_credito, origen["id_linea_factura"]),
            )

        return {**nota, "valor_devolucion": neto}


def confirmar_nota_credito(conexion, id_nota, id_usuario):
    with conexion.transaction(), conexion.cursor(row_factory=dict_row) as cursor:
        _comprobar_finanzas(cursor, id_usuario)
        cursor.execute(
            """
            SELECT estado_documento, id_documento_referencia AS id_factura, id_proveedor,
                   observaciones, monto_neto_final
            FROM documentos_compra
            WHERE id_documento_compra = %s AND tipo_doc = 'NOTA_CREDITO'
            FOR UPDATE
            """,
            (id_nota,),
        )
        nota = cursor.fetchone()
        if nota is None:
            raise ValueError("La nota de crédito no existe.")
        if nota["estado_documento"] == "CONFIRMADO":
            return False
        if nota["estado_documento"] != "BORRADOR" or not (nota["observaciones"] or "").strip():
            raise ValueError("Solo se puede confirmar una nota en borrador con motivo.")

        factura = _factura_confirmada(cursor, nota["id_factura"])
        if nota["id_proveedor"] != factura["id_proveedor"]:
            raise ValueError("El proveedor de la nota debe coincidir con la factura.")
        iva, total = _calcular_total_nota(nota["monto_neto_final"], factura)
        originales = _lineas_factura(cursor, nota["id_factura"])
        cursor.execute(
            """
            SELECT l.id_linea_compra, l.id_articulo, l.cantidad, l.costo_unitario_tasado,
                   d.id_linea_factura, d.id_movimiento_reversa
            FROM lineas_compra AS l
            LEFT JOIN devoluciones_nota_credito AS d ON d.id_linea_credito = l.id_linea_compra
            WHERE l.id_documento_compra = %s
            ORDER BY l.id_articulo, l.id_linea_compra
            FOR UPDATE OF l
            """,
            (id_nota,),
        )
        lineas = cursor.fetchall()
        if not lineas:
            raise ValueError("La nota de crédito debe tener al menos una línea.")

        vinculadas = []
        for linea in lineas:
            origen = originales.get(linea["id_linea_factura"])
            _validar_linea(origen, linea["cantidad"])
            if (
                linea["id_articulo"] != origen["id_articulo"]
                or linea["costo_unitario_tasado"] != origen["costo_unitario_tasado"]
                or linea["id_movimiento_reversa"] is not None
            ):
                raise ValueError("La línea de la nota no coincide con el ingreso original.")
            vinculadas.append((linea, origen))

        # Usa el orden de bloqueo de las reversas operativas: ingreso, luego artículo.
        ingresos = sorted({origen["id_movimiento_ingreso"] for _, origen in vinculadas})
        cursor.execute(
            """
            SELECT id_movimiento FROM movimientos_cardex
            WHERE id_movimiento = ANY(%s) ORDER BY id_movimiento FOR UPDATE
            """,
            (ingresos,),
        )
        cursor.fetchall()
        ids_articulos = sorted({linea["id_articulo"] for linea, _ in vinculadas})
        cursor.execute(
            """
            SELECT id_articulo, stock_fisico, stock_comprometido, costo_promedio_pmp, precio_lista
            FROM articulos WHERE id_articulo = ANY(%s) ORDER BY id_articulo FOR UPDATE
            """,
            (ids_articulos,),
        )
        articulos = {fila["id_articulo"]: fila for fila in cursor.fetchall()}
        valores_existencia = {
            id_articulo: fila["stock_fisico"] * fila["costo_promedio_pmp"]
            for id_articulo, fila in articulos.items()
        }

        compensaciones = []
        for linea, origen in vinculadas:
            cantidad = linea["cantidad"]
            if cantidad + _cantidad_devuelta(cursor, origen) > origen["cantidad"]:
                raise ValueError("La devolución supera el saldo de la línea original.")

            id_articulo = linea["id_articulo"]
            articulo = articulos[id_articulo]
            if cantidad > articulo["stock_fisico"] - articulo["stock_comprometido"]:
                raise ValueError(f"Stock disponible insuficiente para devolver el artículo {id_articulo}.")

            costo_original = origen["costo_unitario_tasado"]
            nuevo_stock = articulo["stock_fisico"] - cantidad
            valores_existencia[id_articulo] -= cantidad * costo_original
            nuevo_pmp = articulo["costo_promedio_pmp"]
            if nuevo_stock:
                valor = valores_existencia[id_articulo]
                if not valor.is_finite() or valor < 0:
                    raise ValueError("La devolución excede el valor contable del stock disponible.")
                nuevo_pmp = (valor / nuevo_stock).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
                if nuevo_pmp > LIMITE_COSTO:
                    raise ValueError("El PMP resultante excede la precisión admitida.")

            cursor.execute(
                "UPDATE articulos SET stock_fisico = %s, costo_promedio_pmp = %s WHERE id_articulo = %s",
                (nuevo_stock, nuevo_pmp, id_articulo),
            )
            cursor.execute(
                """
                INSERT INTO movimientos_cardex (
                    id_articulo, id_usuario, id_documento_compra, tipo_movimiento,
                    cantidad, saldo_stock_resultante, costo_pmp_momento,
                    precio_lista_momento, observaciones
                ) VALUES (%s, %s, %s, 'REVERSA', %s, %s, %s, %s, %s)
                RETURNING id_movimiento
                """,
                (
                    id_articulo, id_usuario, id_nota, -cantidad, nuevo_stock,
                    nuevo_pmp, articulo["precio_lista"], nota["observaciones"],
                ),
            )
            id_reversa = cursor.fetchone()["id_movimiento"]
            cursor.execute(
                """
                UPDATE devoluciones_nota_credito SET id_movimiento_reversa = %s
                WHERE id_linea_credito = %s
                """,
                (id_reversa, linea["id_linea_compra"]),
            )
            articulo["stock_fisico"] = nuevo_stock
            articulo["costo_promedio_pmp"] = nuevo_pmp
            compensaciones.append(id_reversa)

        cursor.execute(
            """
            UPDATE documentos_compra
            SET estado_documento = 'CONFIRMADO', reversa_nc_aplicada = TRUE,
                id_confirmador_nc = %s, fecha_confirmacion_nc = CURRENT_TIMESTAMP,
                monto_iva_total = %s, monto_total = %s
            WHERE id_documento_compra = %s
            """,
            (id_usuario, iva, total, id_nota),
        )
        cursor.execute(
            """
            INSERT INTO bitacora_auditoria (
                id_usuario, entidad_afectada, id_registro_afectado, accion,
                valor_anterior_json, valor_nuevo_json, motivo
            ) VALUES (
                %s, 'documentos_compra', %s, 'REVERSA_NOTA_CREDITO',
                '{"estado_documento": "BORRADOR"}',
                jsonb_build_object('estado_documento', 'CONFIRMADO', 'id_factura', %s::integer,
                                   'movimientos_reversa', to_jsonb(%s::bigint[])), %s
            )
            """,
            (id_usuario, str(id_nota), nota["id_factura"], compensaciones, nota["observaciones"]),
        )
        return True


def listar_notas_credito(cursor, *, termino="", limite=50, offset=0):
    cursor.execute(
        """
        SELECT n.id_documento_compra, n.id_documento_referencia AS id_factura,
               n.folio_documento, n.fecha_emision, n.estado_documento,
               n.id_usuario_creador, n.id_confirmador_nc, n.fecha_confirmacion_nc,
               n.monto_neto_final AS valor_devolucion, n.monto_neto_final,
               n.monto_iva_total, n.monto_total, n.observaciones AS motivo
        FROM documentos_compra AS n JOIN proveedores AS p USING (id_proveedor)
        WHERE n.tipo_doc = 'NOTA_CREDITO'
          AND (%s = '' OR strpos(lower(n.folio_documento || ' ' || p.razon_social), lower(%s)) > 0)
        ORDER BY n.id_documento_compra DESC LIMIT %s OFFSET %s
        """,
        (termino, termino, limite, offset),
    )
    return cursor.fetchall()
