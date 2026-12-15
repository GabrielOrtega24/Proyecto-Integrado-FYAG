"""
Pruebas unitarias e integrales QA — Valorización Dual (RN-14), Ocultamiento de
Costos al Técnico (RN-15), Stock No Negativo (RN-17) y Bitácora Forense (RN-06).
"""

from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from rest_framework import serializers
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_maestros.models import Articulo, Categoria, Cliente
from app_maestros.serializers import ArticuloTecnicoSerializer
from app_obras.models import Obra
from .models import EgresoObra, MovimientoCardex, ReversaCardex
from .services import ejecutar_despacho_seguro_a_obra


class DespachoSeguroYSeguridadTests(TestCase):
    def setUp(self):
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        self.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.bodeguero = Usuario.objects.create_user(
            rut="13456789-9",
            email="bodega@fyag.cl",
            nombre_completo="Camila Rojas",
            rol=self.rol_bodega,
            password="ClaveBodega2026!",
        )
        self.supervisor = Usuario.objects.create_user(
            rut="14567890-0",
            email="supervisor@fyag.cl",
            nombre_completo="Rodrigo Paredes",
            rol=self.rol_sup,
            password="ClaveSupervisor2026!",
        )
        self.categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="VAL-DANFOSS-01",
            nombre="Válvula Expansión Danfoss",
            ubicacion_bodega="Cajón C-09",
            stock_fisico=Decimal("20.00"),
            stock_comprometido=Decimal("0.00"),
            costo_promedio_pmp=Decimal("40000.00"),
            precio_lista=Decimal("55000.00"),
        )
        self.cliente = Cliente.objects.create(
            rut="77111222-6",
            razon_social="Agrocomercial San Pedro SpA",
            giro="Packing fruta",
            direccion="Camino a Pinto Km 12",
            region="Ñuble",
            comuna="Coihueco",
            ciudad="Chillán",
            representante_legal_nombre="Roberto Alarcón",
            representante_legal_rut="10222333-0",
        )
        self.obra_activa = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            codigo_obra="OB-2026-038",
            nombre_proyecto="Cámara Frigorífica Planta Norte",
            ubicacion_planta="Coihueco",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("4500000.00"),
        )

    def test_cp_int_01_despacho_valorizacion_dual_y_bitacora(self):
        mov = ejecutar_despacho_seguro_a_obra(
            usuario=self.bodeguero,
            id_obra=self.obra_activa.id_obra,
            id_articulo=self.articulo.id_articulo,
            cantidad=Decimal("4.00"),
            receptor_nombre="Jorge Muñoz",
        )
        self.articulo.refresh_from_db()
        self.obra_activa.refresh_from_db()

        self.assertEqual(self.articulo.stock_fisico, Decimal("16.00"))
        self.assertEqual(self.obra_activa.costo_acumulado_real, Decimal("160000.00"))
        egreso = EgresoObra.objects.get(movimiento=mov)
        self.assertEqual(egreso.costo_imputado_pmp, Decimal("160000.00"))
        self.assertEqual(egreso.valor_imputado_lista, Decimal("220000.00"))
        self.assertEqual(BitacoraAuditoria.objects.filter(accion="EGRESO_OBRA").count(), 1)

    def test_cp_rn17_rechaza_despacho_con_stock_insuficiente(self):
        with self.assertRaises(serializers.ValidationError):
            ejecutar_despacho_seguro_a_obra(
                usuario=self.bodeguero,
                id_obra=self.obra_activa.id_obra,
                id_articulo=self.articulo.id_articulo,
                cantidad=Decimal("25.00"),
            )

    def test_cp_rn18_rechaza_despacho_a_obra_finalizada(self):
        self.obra_activa.estado_actual = "FINALIZADA"
        self.obra_activa.save(update_fields=["estado_actual"])
        with self.assertRaises(serializers.ValidationError):
            ejecutar_despacho_seguro_a_obra(
                usuario=self.bodeguero,
                id_obra=self.obra_activa.id_obra,
                id_articulo=self.articulo.id_articulo,
                cantidad=Decimal("1.00"),
            )

    def test_cp_rn15_serializer_tecnico_oculta_costos_y_precios(self):
        data = ArticuloTecnicoSerializer(self.articulo).data
        self.assertNotIn("costo_promedio_pmp", data)
        self.assertNotIn("precio_lista", data)
        self.assertNotIn("ultimo_costo_compra", data)
        self.assertEqual(data["codigo_sku"], "VAL-DANFOSS-01")


    def _solicitar_despacho(self, usuario, **campos):
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)
        datos = {
            "id_articulo": self.articulo.pk,
            "id_obra": self.obra_activa.pk,
            "cantidad": "4.00",
            **campos,
        }
        return cliente.post(reverse("inventario-despacho"), datos, format="json")

    def test_api_despacha_a_una_obra_propia_y_devuelve_movimiento(self):
        respuesta = self._solicitar_despacho(self.supervisor, receptor_nombre="Jorge Muñoz")

        self.assertEqual(respuesta.status_code, 201)
        movimiento = respuesta.json()
        self.assertEqual(movimiento["type"], "EGRESO_OBRA")
        self.assertEqual(movimiento["quantity"], -4)
        self.assertEqual(movimiento["work"], self.obra_activa.codigo_obra)
        self.assertEqual(EgresoObra.objects.get().receptor_nombre, "Jorge Muñoz")

    def test_api_deniega_a_tecnico_y_a_supervisor_no_asignado(self):
        rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO)
        tecnico = Usuario.objects.create_user(
            rut="15678901-1", email="tecnico@fyag.cl", nombre_completo="Técnico", rol=rol_tecnico
        )
        otro_supervisor = Usuario.objects.create_user(
            rut="16789012-1", email="otro@fyag.cl", nombre_completo="Otro Supervisor", rol=self.rol_sup
        )

        self.assertEqual(self._solicitar_despacho(tecnico).status_code, 403)
        self.assertEqual(self._solicitar_despacho(otro_supervisor).status_code, 403)
        self.assertFalse(MovimientoCardex.objects.exists())

    def test_despacho_libera_el_stock_comprometido(self):
        self.articulo.stock_comprometido = Decimal("6.00")
        self.articulo.save(update_fields=["stock_comprometido"])

        ejecutar_despacho_seguro_a_obra(
            usuario=self.bodeguero,
            id_obra=self.obra_activa.id_obra,
            id_articulo=self.articulo.id_articulo,
            cantidad=Decimal("4.00"),
        )
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("16.00"))
        self.assertEqual(self.articulo.stock_comprometido, Decimal("2.00"))

        ejecutar_despacho_seguro_a_obra(
            usuario=self.bodeguero,
            id_obra=self.obra_activa.id_obra,
            id_articulo=self.articulo.id_articulo,
            cantidad=Decimal("4.00"),
        )
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_comprometido, Decimal("0.00"))

    def test_api_valida_articulo_obra_cantidad_y_stock_disponible(self):
        self.assertEqual(self._solicitar_despacho(self.bodeguero, id_articulo=9999).status_code, 404)
        self.assertEqual(self._solicitar_despacho(self.bodeguero, id_obra=9999).status_code, 404)
        self.assertEqual(self._solicitar_despacho(self.bodeguero, cantidad="0.001").status_code, 400)

        self.articulo.stock_comprometido = Decimal("17.00")
        self.articulo.save(update_fields=["stock_comprometido"])
        self.assertEqual(self._solicitar_despacho(self.bodeguero).status_code, 400)

        self.articulo.activo = False
        self.articulo.save(update_fields=["activo"])
        self.assertEqual(self._solicitar_despacho(self.bodeguero).status_code, 404)
        self.assertFalse(MovimientoCardex.objects.exists())


class ReversasYMovimientosEspecialesTests(TestCase):
    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        self.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        self.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.bodeguero = Usuario.objects.create_user(
            rut="13456789-9", email="bodega@fyag.cl", nombre_completo="Camila Rojas", rol=self.rol_bodega
        )
        self.supervisor = Usuario.objects.create_user(
            rut="14567890-0", email="supervisor@fyag.cl", nombre_completo="Rodrigo Paredes", rol=self.rol_sup
        )
        self.consulta = Usuario.objects.create_user(
            rut="17777777-7", email="consulta@fyag.cl", nombre_completo="Auditor", rol=self.rol_consulta
        )
        self.categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="VAL-DANFOSS-01",
            nombre="Válvula Expansión Danfoss",
            ubicacion_bodega="Cajón C-09",
            stock_fisico=Decimal("20.00"),
            stock_comprometido=Decimal("0.00"),
            costo_promedio_pmp=Decimal("40000.00"),
            precio_lista=Decimal("55000.00"),
        )
        self.cliente = Cliente.objects.create(
            rut="77111222-6",
            razon_social="Agrocomercial San Pedro SpA",
            giro="Packing fruta",
            direccion="Camino a Pinto Km 12",
            region="Ñuble",
            comuna="Coihueco",
            ciudad="Chillán",
            representante_legal_nombre="Roberto Alarcón",
            representante_legal_rut="10222333-0",
        )
        self.obra = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            codigo_obra="OB-2026-038",
            nombre_proyecto="Cámara Frigorífica Planta Norte",
            ubicacion_planta="Coihueco",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("4500000.00"),
        )

    def _cliente(self, usuario) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=usuario)
        return client

    def test_cp_rn01_a_rn03_flujo_completo_solicitud_y_aprobacion_reversa(self):
        mov_egreso = ejecutar_despacho_seguro_a_obra(
            usuario=self.bodeguero,
            id_obra=self.obra.pk,
            id_articulo=self.articulo.pk,
            cantidad=Decimal("5.00"),
        )
        self.articulo.refresh_from_db()
        self.obra.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("15.00"))
        self.assertEqual(self.obra.costo_acumulado_real, Decimal("200000.00"))

        bodega_client = self._cliente(self.bodeguero)
        admin_client = self._cliente(self.admin)

        # Solicitud de reversa sin motivo falla (RN-02)
        self.assertEqual(
            bodega_client.post(
                reverse("inventario-reversas"),
                {"id_movimiento_orig": mov_egreso.pk, "motivo": "   "},
                format="json",
            ).status_code,
            400,
        )

        # Solicitud válida queda PENDIENTE
        resp_sol = bodega_client.post(
            reverse("inventario-reversas"),
            {"id_movimiento_orig": mov_egreso.pk, "motivo": "Error de digitación en cantidad"},
            format="json",
        )
        self.assertEqual(resp_sol.status_code, 201)
        id_reversa = resp_sol.json()["id"]
        self.assertEqual(resp_sol.json()["status"], "PENDIENTE")

        # Bodega NO puede autorizar su propia reversa (RN-03) y DELETE está prohibido (RN-01)
        url_resolver = reverse("inventario-resolver-reversa", kwargs={"id_reversa": id_reversa})
        self.assertEqual(
            bodega_client.post(url_resolver, {"aprobar": True}, format="json").status_code,
            403,
        )
        self.assertEqual(
            bodega_client.delete(reverse("inventario-movimientos")).status_code,
            403,
        )

        # Admin General aprueba -> restaura stock, rebaja costo obra y crea movimiento REVERSA
        resp_aprobar = admin_client.post(
            url_resolver,
            {"aprobar": True, "observacion": "Aprobado tras revisión de guía"},
            format="json",
        )
        self.assertEqual(resp_aprobar.status_code, 200)
        self.assertEqual(resp_aprobar.json()["status"], "APROBADA")
        self.assertIsNotNone(resp_aprobar.json()["compensatoryMovementId"])

        self.articulo.refresh_from_db()
        self.obra.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("20.00"))
        self.assertEqual(self.obra.costo_acumulado_real, Decimal("0.00"))
        self.assertTrue(MovimientoCardex.objects.filter(tipo_movimiento="REVERSA", cantidad=Decimal("5.00")).exists())

        # No permite duplicar reversa sobre el mismo movimiento ya revertido
        self.assertEqual(
            bodega_client.post(
                reverse("inventario-reversas"),
                {"id_movimiento_orig": mov_egreso.pk, "motivo": "Intento duplicado"},
                format="json",
            ).status_code,
            400,
        )

    def test_movimientos_especiales_merma_uso_interno_y_ajuste(self):
        bodega_client = self._cliente(self.bodeguero)
        url_especial = reverse("inventario-movimiento-especial")

        # USO_INTERNO exige destino_uso_interno
        self.assertEqual(
            bodega_client.post(
                url_especial,
                {
                    "id_articulo": self.articulo.pk,
                    "tipo_movimiento": "USO_INTERNO",
                    "cantidad": "2.00",
                    "motivo": "Mantención vehículo flota",
                },
                format="json",
            ).status_code,
            400,
        )

        # MERMA válida rebaja stock
        resp_merma = bodega_client.post(
            url_especial,
            {
                "id_articulo": self.articulo.pk,
                "tipo_movimiento": "MERMA",
                "cantidad": "3.00",
                "motivo": "Empaque dañado en estante",
            },
            format="json",
        )
        self.assertEqual(resp_merma.status_code, 201)
        self.assertEqual(resp_merma.json()["quantity"], -3)
        self.assertEqual(resp_merma.json()["balanceAfter"], 17)

        # AJUSTE_INVENTARIO positivo suma stock
        resp_ajuste = bodega_client.post(
            url_especial,
            {
                "id_articulo": self.articulo.pk,
                "tipo_movimiento": "AJUSTE_INVENTARIO",
                "cantidad": "1.00",
                "motivo": "Sobrante detectado en conteo físico",
            },
            format="json",
        )
        self.assertEqual(resp_ajuste.status_code, 201)
        self.assertEqual(resp_ajuste.json()["balanceAfter"], 18)

        # Perfil Consulta puede leer Cardex y Reversas pero no mutar
        consulta_client = self._cliente(self.consulta)
        self.assertEqual(consulta_client.get(reverse("inventario-movimientos")).status_code, 200)
        self.assertEqual(consulta_client.get(reverse("inventario-reversas")).status_code, 200)
        self.assertEqual(
            consulta_client.post(
                url_especial,
                {
                    "id_articulo": self.articulo.pk,
                    "tipo_movimiento": "MERMA",
                    "cantidad": "1.00",
                    "motivo": "Intento consulta",
                },
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(ReversaCardex.objects.count(), 0)
        self.assertTrue(BitacoraAuditoria.objects.filter(accion="MERMA").exists())
