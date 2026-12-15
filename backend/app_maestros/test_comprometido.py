"""Reserva manual de stock comprometido: Bodega fija cuántas unidades quedan
reservadas (con motivo y bitácora) y el semáforo mide sobre lo disponible."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_FINANZAS,
    ROL_TECNICO,
)

from .models import Articulo, Categoria


class ReservaStockComprometidoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = cls.crear_usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.bodega = cls.crear_usuario(ROL_BODEGA, "13456789-9")
        cls.finanzas = cls.crear_usuario(ROL_FINANZAS, "12345678-5")
        cls.tecnico = cls.crear_usuario(ROL_TECNICO, "16666666-6")

    @staticmethod
    def crear_usuario(nombre_rol, rut):
        rol = Rol.objects.create(nombre_rol=nombre_rol, nivel_acceso=5)
        return Usuario.objects.create_user(
            rut=rut, email=f"{rut}@example.test", nombre_completo=nombre_rol, rol=rol,
        )

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.bodega)
        self.categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="REP-001",
            nombre="Filtro de aceite",
            ubicacion_bodega="A-1",
            stock_fisico=Decimal("10.00"),
            stock_minimo_critico=Decimal("6.00"),
        )
        self.url = reverse("inventario-articulo-reserva", args=[self.articulo.pk])

    def _reservar(self, stock_comprometido, motivo="Reserva para OB-2026-039", usuario=None):
        if usuario is not None:
            self.api.force_authenticate(user=usuario)
        return self.api.post(
            self.url,
            {"stock_comprometido": stock_comprometido, "motivo": motivo},
            format="json",
        )

    def test_bodega_fija_el_comprometido_con_bitacora(self):
        respuesta = self._reservar("5.00")

        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertEqual(Decimal(str(respuesta.data["stockComprometido"])), Decimal("5.00"))
        self.assertEqual(Decimal(str(respuesta.data["stockDisponible"])), Decimal("5.00"))
        self.assertEqual(respuesta.data["stockStatus"], "CRITICAL")
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_comprometido, Decimal("5.00"))
        registro = BitacoraAuditoria.objects.get(accion="ACTUALIZAR_STOCK_COMPROMETIDO")
        self.assertEqual(registro.valor_anterior_json["stock_comprometido"], "0.00")
        self.assertEqual(registro.valor_nuevo_json["stock_comprometido"], "5.00")
        self.assertEqual(registro.motivo, "Reserva para OB-2026-039")

    def test_liberar_la_reserva_devuelve_la_disponibilidad(self):
        self._reservar("5.00")

        respuesta = self._reservar("0.00", motivo="Se despachó el material reservado")

        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertEqual(Decimal(str(respuesta.data["stockDisponible"])), Decimal("10.00"))
        self.assertEqual(respuesta.data["stockStatus"], "OK")

    def test_rechaza_comprometido_sobre_el_fisico_y_valores_invalidos(self):
        self.assertEqual(self._reservar("11.00").status_code, 400)
        self.assertEqual(self._reservar("-1.00").status_code, 400)
        self.assertEqual(self._reservar("2.00", motivo="ok").status_code, 400)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_comprometido, Decimal("0.00"))

    def test_solo_admin_y_bodega_pueden_reservar(self):
        self.assertEqual(self._reservar("2.00", usuario=self.admin).status_code, 200)
        self.assertEqual(self._reservar("2.00", usuario=self.tecnico).status_code, 403)
        self.assertEqual(self._reservar("2.00", usuario=self.finanzas).status_code, 403)

    def test_articulo_inexistente_es_404(self):
        self.api.force_authenticate(user=self.bodega)
        url = reverse("inventario-articulo-reserva", args=[9999])
        respuesta = self.api.post(
            url, {"stock_comprometido": "1.00", "motivo": "Reserva de prueba"}, format="json",
        )
        self.assertEqual(respuesta.status_code, 404)
