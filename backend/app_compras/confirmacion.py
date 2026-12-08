from decimal import Decimal, ROUND_HALF_UP

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .guias import GuiasSinConfiguracion, conciliacion_habilitada, conciliar_factura
from .pmp import calcular_pmp


# Confirma la compra y registra sus efectos en inventario en una transacción.
def confirmar_compra(
    conexion: Connection, id_documento_compra: int, id_usuario_confirmador: int
) -> bool:
    with conexion.transaction(), conexion.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT 1
            FROM usuarios AS u JOIN roles AS r USING (id_rol)
            WHERE u.id_usuario = %s AND u.activo AND r.activo
              AND r.nombre_rol IN ('Administrador General', 'Administrativo y Finanzas')
            """,
            (id_usuario_confirmador,),
        )
        if cursor.fetchone() is None:
            raise PermissionError("Solo Administración puede confirmar compras.")

        cursor.execute(
            """
            SELECT tipo_doc, estado_documento, folio_documento, id_proveedor
            FROM documentos_compra
            WHERE id_documento_compra = %s
            FOR UPDATE
            """,
            (id_documento_compra,),
        )
        documento = cursor.fetchone()
        if documento is None:
            raise ValueError("El documento de compra no existe.")
        if documento["tipo_doc"] == "NOTA_CREDITO":
            raise ValueError("La nota de crédito debe seguir su flujo de reversa.")
        if documento["estado_documento"] == "CONFIRMADO":
            return False
        if documento["estado_documento"] != "BORRADOR":
            raise ValueError("Solo se puede confirmar una compra en borrador.")

        if documento["tipo_doc"] == "GUIA_DESPACHO" and not conciliacion_habilitada(cursor):
            raise GuiasSinConfiguracion

        cursor.execute(
            """
            SELECT id_linea_compra, id_articulo, cantidad, costo_unitario_tasado, precio_unitario_lista
            FROM lineas_compra
            WHERE id_documento_compra = %s
            ORDER BY id_articulo, id_linea_compra
            FOR UPDATE
            """,
            (id_documento_compra,),
        )
        lineas = cursor.fetchall()
        if not lineas:
            raise ValueError("La compra debe tener al menos una línea.")

        ids_guias = []
        if documento["tipo_doc"] == "FACTURA":
            ids_guias = conciliar_factura(
                cursor, id_documento_compra, documento["id_proveedor"], lineas,
            )
        if ids_guias:
            # Los ingresos se registraron al confirmar las guías.
            lineas = ()

        pmp_por_articulo: dict[int, Decimal] = {}
        registrar_ingresos = False
        if documento["tipo_doc"] == "FACTURA":
            cursor.execute("SELECT to_regclass('ingresos_linea_compra') IS NOT NULL AS habilitado")
            registrar_ingresos = cursor.fetchone()["habilitado"]

        for linea in lineas:
            id_articulo = linea["id_articulo"]
            cursor.execute(
                """
                SELECT stock_fisico, costo_promedio_pmp, precio_lista, activo
                FROM articulos
                WHERE id_articulo = %s
                FOR UPDATE
                """,
                (id_articulo,),
            )
            articulo = cursor.fetchone()
            if not articulo["activo"]:
                raise ValueError(f"El artículo {id_articulo} está inactivo.")

            cantidad = linea["cantidad"]
            costo_efectivo = linea["costo_unitario_tasado"]
            precio_referencia = linea["precio_unitario_lista"]
            precio_lista = precio_referencia or articulo["precio_lista"]
            if not precio_referencia.is_finite() or not precio_lista.is_finite():
                raise ValueError(f"El precio de lista del artículo {id_articulo} debe ser finito.")

            stock_nuevo = articulo["stock_fisico"] + cantidad
            # Conserva el PMP sin redondear entre líneas del mismo artículo.
            pmp_exacto = calcular_pmp(
                articulo["stock_fisico"],
                pmp_por_articulo.get(id_articulo, articulo["costo_promedio_pmp"]),
                cantidad,
                costo_efectivo,
            )
            pmp_por_articulo[id_articulo] = pmp_exacto
            pmp_nuevo = pmp_exacto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            cursor.execute(
                """
                UPDATE articulos
                SET stock_fisico = %s, costo_promedio_pmp = %s,
                    ultimo_costo_compra = %s, precio_lista = %s,
                    fecha_ultima_actualizacion_precio = clock_timestamp()
                WHERE id_articulo = %s
                RETURNING fecha_ultima_actualizacion_precio
                """,
                (stock_nuevo, pmp_nuevo, costo_efectivo, precio_lista, id_articulo),
            )
            fecha_registro = cursor.fetchone()["fecha_ultima_actualizacion_precio"]
            cursor.execute(
                """
                INSERT INTO historial_precios_compra (
                    id_articulo, id_documento_compra,
                    costo_unitario_tasado, precio_lista_referencia,
                    fecha_actualizacion, provisional
                ) VALUES (%s, %s, %s, %s, %s, FALSE)
                """,
                (id_articulo, id_documento_compra, costo_efectivo, precio_referencia, fecha_registro),
            )
            cursor.execute(
                """
                INSERT INTO movimientos_cardex (
                    id_articulo, id_usuario, id_documento_compra, tipo_movimiento,
                    cantidad, saldo_stock_resultante, costo_pmp_momento,
                    precio_lista_momento, fecha_hora
                ) VALUES (%s, %s, %s, 'INGRESO', %s, %s, %s, %s, %s)
                RETURNING id_movimiento
                """,
                (
                    id_articulo, id_usuario_confirmador, id_documento_compra,
                    cantidad, stock_nuevo, pmp_nuevo, precio_lista, fecha_registro,
                ),
            )

            if registrar_ingresos:
                id_movimiento = cursor.fetchone()["id_movimiento"]
                cursor.execute(
                    "INSERT INTO ingresos_linea_compra (id_linea_compra, id_movimiento) VALUES (%s, %s)",
                    (linea["id_linea_compra"], id_movimiento),
                )

        cursor.execute(
            """
            UPDATE documentos_compra
            SET estado_documento = 'CONFIRMADO'
            WHERE id_documento_compra = %s
            """,
            (id_documento_compra,),
        )
        cursor.execute(
            """
            INSERT INTO bitacora_auditoria (
                id_usuario, entidad_afectada, id_registro_afectado, accion,
                valor_anterior_json, valor_nuevo_json, motivo
            ) VALUES (
                %s, 'documentos_compra', %s, 'CONFIRMAR_COMPRA',
                '{"estado_documento": "BORRADOR"}',
                jsonb_build_object('estado_documento', 'CONFIRMADO', 'folio', %s::text) || %s,
                %s
            )
            """,
            (
                id_usuario_confirmador, str(id_documento_compra), documento["folio_documento"],
                Jsonb({"ids_guias": ids_guias} if ids_guias else {}),
                "Conciliación de factura con guías ya recibidas" if ids_guias
                else "Confirmación de compra e ingreso en bodega",
            ),
        )
        return True
