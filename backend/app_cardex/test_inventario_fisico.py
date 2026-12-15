from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_TECNICO
from app_maestros.models import Articulo, Categoria

from .models import DetalleInventario, MovimientoCardex


class InventarioFisicoTests(TestCase):
    def setUp(self):
        self.bodega = self.crear_usuario(ROL_BODEGA, "13456789-9")
        self.admin = self.crear_usuario(ROL_ADMIN_GENERAL, "11111111-1")
        self.tecnico = self.crear_usuario(ROL_TECNICO, "15678901-1")
        categoria = Categoria.objects.create(nombre="Materiales", codigo_prefijo="MAT")
        self.articulo = Articulo.objects.create(
            categoria=categoria, codigo_sku="MAT-01", nombre="Material de prueba",
            ubicacion_bodega="A-01", stock_fisico=Decimal("12.50"),
        )
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.bodega)
        self.lista = reverse("inventario-fisico-lista")
        respuesta = self.cliente.post(
            self.lista, {"id_usuario_bodega": self.admin.pk, "estado": "FINALIZADO"}, format="json",
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data["id_usuario_bodega"], self.bodega.pk)
        self.assertEqual(respuesta.data["estado"], "EN_PROCESO")
        self.inventario_id = respuesta.data["id_inventario"]
        self.detalle = reverse("inventario-fisico-detalle", args=[self.inventario_id])
        self.linea = reverse("inventario-fisico-conteo", args=[self.inventario_id, self.articulo.pk])
        self.cierre = reverse("inventario-fisico-cierre", args=[self.inventario_id])

    @staticmethod
    def crear_usuario(rol, rut):
        return Usuario.objects.create_user(
            rut=rut, email=f"{rut}@example.test", nombre_completo=rol,
            rol=Rol.objects.create(nombre_rol=rol, nivel_acceso=1),
        )

    def test_conserva_esperado_y_cierra_sin_mutar_inventario(self):
        self.assertEqual(self.cliente.post(self.cierre).status_code, 400)
        self.assertEqual(
            self.cliente.put(self.linea, {"stock_fisico_contado": "-0.01"}).status_code, 400
        )
        self.assertEqual(
            self.cliente.put(self.linea, {"stock_fisico_contado": "0.001"}).status_code, 400
        )
        primero = self.cliente.put(
            self.linea, {"stock_fisico_contado": "0.00", "stock_sistema_esperado": "99.00"},
        )
        self.assertEqual(primero.status_code, 200)
        self.assertEqual(primero.data["stock_sistema_esperado"], "12.50")
        self.assertEqual(primero.data["stock_fisico_contado"], "0.00")
        self.assertEqual(primero.data["diferencia_merma"], "-12.50")

        Articulo.objects.filter(pk=self.articulo.pk).update(stock_fisico=Decimal("20.00"))
        correccion = self.cliente.put(self.linea, {"stock_fisico_contado": "13.75"})
        self.assertEqual(correccion.status_code, 200)
        self.assertEqual(correccion.data["stock_sistema_esperado"], "12.50")
        self.assertEqual(correccion.data["diferencia_merma"], "1.25")
        self.assertEqual(
            self.cliente.put(self.linea, {"stock_fisico_contado": "13.75"}).data, correccion.data
        )
        self.assertEqual(DetalleInventario.objects.count(), 1)

        cierre = self.cliente.post(self.cierre)
        self.assertEqual(cierre.status_code, 200)
        self.assertEqual(cierre.data["estado"], "FINALIZADO")
        self.assertEqual(self.cliente.post(self.cierre).data, cierre.data)
        self.assertEqual(self.cliente.put(self.linea, {"stock_fisico_contado": "1"}).status_code, 409)
        self.assertEqual(BitacoraAuditoria.objects.count(), 4)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("20.00"))
        self.assertFalse(MovimientoCardex.objects.exists())

    def test_administracion_consulta_y_solo_bodega_muta(self):
        self.cliente.put(self.linea, {"stock_fisico_contado": "10.00"})
        self.cliente.force_authenticate(user=self.admin)
        lista = self.cliente.get(self.lista)
        self.assertEqual(lista.status_code, 200)
        self.assertEqual(lista.data["results"][0]["id_inventario"], self.inventario_id)
        detalle = self.cliente.get(self.detalle)
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.data["detalles"][0]["diferencia_merma"], "-2.50")
        self.assertEqual(self.cliente.post(self.lista).status_code, 403)
        self.assertEqual(self.cliente.put(self.linea, {"stock_fisico_contado": "13"}).status_code, 403)
        self.assertEqual(self.cliente.post(self.cierre).status_code, 403)
        self.cliente.force_authenticate(user=self.tecnico)
        self.assertEqual(self.cliente.get(self.detalle).status_code, 403)
        self.assertEqual(self.cliente.get(self.lista).status_code, 403)


    def test_ajuste_requiere_admin_y_conteo_cerrado_y_es_idempotente(self):
        ruta = reverse("inventario-fisico-aprobar-ajuste", args=[self.inventario_id, self.articulo.pk])
        self.cliente.put(self.linea, {"stock_fisico_contado": "10.00"})
        self.assertEqual(self.cliente.post(ruta, {"motivo": "Diferencia revisada"}).status_code, 403)
        self.cliente.force_authenticate(user=self.admin)
        self.assertEqual(self.cliente.post(ruta, {"motivo": "Diferencia revisada"}).status_code, 409)
        self.cliente.force_authenticate(user=self.bodega)
        self.assertEqual(self.cliente.post(self.cierre).status_code, 200)

        self.cliente.force_authenticate(user=self.admin)
        respuesta = self.cliente.post(ruta, {"motivo": "Diferencia revisada"})
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertTrue(respuesta.data["ajuste_aplicado"])
        movimiento = MovimientoCardex.objects.get(pk=respuesta.data["id_movimiento_ajuste"])
        self.assertEqual(movimiento.usuario_id, self.admin.pk)
        self.assertEqual(movimiento.tipo_movimiento, "AJUSTE_INVENTARIO")
        self.assertEqual(movimiento.cantidad, Decimal("-2.50"))
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("10.00"))
        self.assertEqual(self.cliente.post(ruta).data, respuesta.data)
        self.assertEqual(MovimientoCardex.objects.count(), 1)
        self.assertEqual(BitacoraAuditoria.objects.filter(accion="APROBAR_AJUSTE_INVENTARIO").count(), 1)

    def test_aprobacion_rechaza_conteo_si_cambio_el_stock_desde_la_captura(self):
        self.cliente.put(self.linea, {"stock_fisico_contado": "10.00"})
        self.cliente.post(self.cierre)
        Articulo.objects.filter(pk=self.articulo.pk).update(stock_fisico=Decimal("9.50"))
        self.cliente.force_authenticate(user=self.admin)
        ruta = reverse("inventario-fisico-aprobar-ajuste", args=[self.inventario_id, self.articulo.pk])
        self.assertEqual(self.cliente.post(ruta, {"motivo": "Diferencia revisada"}).status_code, 409)
        self.assertFalse(MovimientoCardex.objects.exists())
