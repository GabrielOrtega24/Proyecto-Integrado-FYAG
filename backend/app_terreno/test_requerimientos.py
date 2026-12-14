"""Requerimientos de terreno → cotización (CU-11 → CU-10).

Cubre el levantamiento en terreno, el aislamiento por perfil, la conversión a
presupuesto en BORRADOR, el rechazo con motivo, la idempotencia y la bitácora.
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_maestros.models import Cliente
from app_obras.models import Obra
from app_presupuestos.models import Presupuesto

from .models import RequerimientoTerreno


class RequerimientosTerrenoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        roles = {
            nombre: Rol.objects.create(nombre_rol=nombre, nivel_acceso=5)
            for nombre in (ROL_ADMIN_GENERAL, ROL_FINANZAS, ROL_SUPERVISOR, ROL_TECNICO)
        }

        def usuario(nombre_rol, rut):
            return Usuario.objects.create_user(
                rut=rut, email=f"{rut}@example.test",
                nombre_completo=nombre_rol, rol=roles[nombre_rol],
            )

        cls.admin = usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.finanzas = usuario(ROL_FINANZAS, "12345678-5")
        cls.supervisor = usuario(ROL_SUPERVISOR, "14567890-0")
        cls.tecnico = usuario(ROL_TECNICO, "15678901-1")
        cls.otro_tecnico = usuario(ROL_TECNICO, "16666666-6")

        cls.cliente = Cliente.objects.create(
            rut="77111222-6", razon_social="Agrocomercial San Pedro SpA",
            giro="Packing fruta", direccion="Camino a Pinto Km 12",
            region="Ñuble", comuna="Coihueco", ciudad="Chillán",
            representante_legal_nombre="Roberto Alarcón",
            representante_legal_rut="10222333-0",
        )
        cls.otro_cliente = Cliente.objects.create(
            rut="77222333-7", razon_social="Frigorífico del Sur SpA",
            giro="Frío industrial", direccion="Ruta 5 Sur Km 400",
            region="Ñuble", comuna="Chillán", ciudad="Chillán",
            representante_legal_nombre="Ana Pérez",
            representante_legal_rut="12345678-5",
        )
        cls.obra = Obra.objects.create(
            cliente=cls.cliente,
            supervisor=cls.supervisor,
            tecnico_responsable=cls.tecnico,
            codigo_obra="OB-2026-038",
            nombre_proyecto="Cámara Frigorífica Planta Norte",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("1000000.00"),
        )

    def setUp(self):
        self.client = APIClient()
        self.url_lista = reverse("terreno-requerimientos")

    def _payload(self, **extra):
        datos = {
            "cliente": self.cliente.pk,
            "obra": self.obra.pk,
            "titulo": "Instalar evaporador adicional",
            "descripcion": "El cliente pide ampliar la cámara con un evaporador nuevo.",
            "prioridad": "ALTA",
            "monto_estimado": "1500000.00",
        }
        datos.update(extra)
        return datos

    def _crear(self, usuario=None, **extra):
        self.client.force_authenticate(user=usuario or self.tecnico)
        return self.client.post(self.url_lista, self._payload(**extra), format="json")

    def _cotizar(self, requerimiento, usuario=None, **extra):
        datos = {"monto_estimado_neto": "1500000.00", "margen_esperado_pct": "20.00"}
        datos.update(extra)
        self.client.force_authenticate(user=usuario or self.finanzas)
        return self.client.post(
            reverse("terreno-cotizar-requerimiento", args=[requerimiento.pk]),
            datos,
            format="json",
        )

    def test_tecnico_levanta_requerimiento_en_su_obra(self):
        respuesta = self._crear()

        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["estado"], "PENDIENTE")
        self.assertEqual(cuerpo["prioridad"], "ALTA")
        self.assertEqual(cuerpo["obra_codigo"], "OB-2026-038")
        self.assertEqual(cuerpo["solicitante_nombre"], ROL_TECNICO)
        self.assertIsNone(cuerpo["presupuesto_id"])
        self.assertNotIn("monto_estimado", cuerpo)
        obras = self.client.get(reverse("terreno-mis-obras")).json()
        self.assertEqual(obras[0]["clientId"], self.cliente.pk)
        self.assertNotIn("monto_estimado", self.client.get(self.url_lista).json()[0])
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                accion="CREAR_REQUERIMIENTO_TERRENO"
            ).exists()
        )

    def test_tecnico_no_levanta_sobre_una_obra_ajena(self):
        self.obra.tecnico_responsable = self.otro_tecnico
        self.obra.save(update_fields=["tecnico_responsable"])

        respuesta = self._crear()

        self.assertEqual(respuesta.status_code, 403, respuesta.content)
        self.assertFalse(RequerimientoTerreno.objects.exists())

    def test_la_obra_debe_pertenecer_al_cliente(self):
        respuesta = self._crear(cliente=self.otro_cliente.pk)

        self.assertEqual(respuesta.status_code, 400, respuesta.content)
        self.assertIn("obra", respuesta.json())

    def test_finanzas_convierte_el_requerimiento_en_cotizacion(self):
        requerimiento = RequerimientoTerreno.objects.get(
            pk=self._crear().json()["id"]
        )

        respuesta = self._cotizar(requerimiento)

        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["estado"], "COTIZADO")
        self.assertEqual(cuerpo["resuelto_por"], ROL_FINANZAS)
        self.assertIsNotNone(cuerpo["presupuesto_id"])

        presupuesto = Presupuesto.objects.get()
        self.assertEqual(presupuesto.estado, "BORRADOR")
        self.assertEqual(presupuesto.cliente_id, self.cliente.pk)
        self.assertEqual(presupuesto.monto_estimado_neto, Decimal("1500000.00"))
        self.assertEqual(presupuesto.usuario_emisor_id, self.finanzas.pk)
        self.assertTrue(presupuesto.codigo_presupuesto.startswith("PRES-"))
        self.assertIn(f"#{requerimiento.pk}", presupuesto.observaciones)

        requerimiento.refresh_from_db()
        self.assertEqual(requerimiento.presupuesto_id, presupuesto.pk)
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                accion="COTIZAR_REQUERIMIENTO_TERRENO"
            ).exists()
        )
        self.assertTrue(BitacoraAuditoria.objects.filter(accion="CREAR_PRESUPUESTO").exists())

    def test_el_tecnico_no_puede_cotizar(self):
        requerimiento = RequerimientoTerreno.objects.get(
            pk=self._crear().json()["id"]
        )

        respuesta = self._cotizar(requerimiento, usuario=self.tecnico)

        self.assertEqual(respuesta.status_code, 403, respuesta.content)
        self.assertFalse(Presupuesto.objects.exists())

    def test_no_se_cotiza_dos_veces(self):
        requerimiento = RequerimientoTerreno.objects.get(
            pk=self._crear().json()["id"]
        )
        self.assertEqual(self._cotizar(requerimiento).status_code, 200)

        segunda = self._cotizar(requerimiento)

        self.assertEqual(segunda.status_code, 409, segunda.content)
        self.assertEqual(Presupuesto.objects.count(), 1)

    def test_rechazo_exige_motivo_y_no_genera_cotizacion(self):
        requerimiento = RequerimientoTerreno.objects.get(
            pk=self._crear().json()["id"]
        )
        url = reverse("terreno-rechazar-requerimiento", args=[requerimiento.pk])
        self.client.force_authenticate(user=self.finanzas)

        sin_motivo = self.client.post(url, {"motivo": "   "}, format="json")
        self.assertEqual(sin_motivo.status_code, 400, sin_motivo.content)

        respuesta = self.client.post(
            url, {"motivo": "El cliente ya compró el equipo por su cuenta."}, format="json"
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()["estado"], "RECHAZADO")
        self.assertFalse(Presupuesto.objects.exists())
        self.assertTrue(
            BitacoraAuditoria.objects.filter(
                accion="RECHAZAR_REQUERIMIENTO_TERRENO"
            ).exists()
        )

    def test_el_tecnico_solo_ve_los_requerimientos_que_levanto(self):
        self._crear()
        self.client.force_authenticate(user=self.otro_tecnico)
        self.client.post(
            self.url_lista,
            self._payload(obra=None, cliente=self.otro_cliente.pk),
            format="json",
        )

        self.client.force_authenticate(user=self.tecnico)
        listado = self.client.get(self.url_lista)

        self.assertEqual(listado.status_code, 200, listado.content)
        self.assertEqual(len(listado.json()), 1)
        self.assertEqual(listado.json()[0]["obra_codigo"], "OB-2026-038")
