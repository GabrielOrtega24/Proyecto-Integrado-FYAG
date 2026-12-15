"""
Pruebas unitarias e integrales del módulo de Terreno PWA (`app_terreno`):
- Aislamiento financiero RN-15 (obras asignadas y catálogo técnico sin costos).
- Sincronización offline idempotente por `uuid_offline_pwa` y discrepancia RN-19.
- Validación de subida multimedia WebP/PNG (MIME real, <300 KB, SHA-256 y RUT firmante).
- Integración real con cierre de obra RN-07 (`obra_tiene_hoja_firmada`).
"""

import io
import shutil
import tempfile
import uuid
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from app_auditoria.models import BitacoraAuditoria
from app_auth.models import Rol, Usuario
from app_auth.permissions import ROL_ADMIN_GENERAL, ROL_BODEGA, ROL_CONSULTA, ROL_SUPERVISOR, ROL_TECNICO
from app_cardex.models import EgresoObra, MovimientoCardex
from app_maestros.models import Articulo, Categoria, Cliente
from app_obras.models import Obra
from app_obras.services import obra_tiene_hoja_firmada

from .models import Checklist, ConsumoMaterial, Evidencia, HojaServicio


def _crear_imagen_bytes(formato: str, size=(64, 64)) -> bytes:
    buffer = io.BytesIO()
    img = Image.new("RGB", size, color=(20, 80, 120))
    img.save(buffer, format=formato)
    return buffer.getvalue()


TEST_MEDIA_DIR = tempfile.mkdtemp(prefix="fyag_test_media_")


@override_settings(MEDIA_ROOT=TEST_MEDIA_DIR)
class OperacionTerrenoPWATests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA_DIR, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        self.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        self.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        self.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=3)
        self.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        self.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin General", rol=self.rol_admin
        )
        self.bodega = Usuario.objects.create_user(
            rut="13333333-3", email="bodega@fyag.cl", nombre_completo="Bodega", rol=self.rol_bodega
        )
        self.supervisor = Usuario.objects.create_user(
            rut="14444444-4", email="sup@fyag.cl", nombre_completo="Supervisor", rol=self.rol_sup
        )
        self.tecnico = Usuario.objects.create_user(
            rut="16666666-6", email="tec1@fyag.cl", nombre_completo="Jorge Muñoz", rol=self.rol_tecnico
        )
        self.otro_tecnico = Usuario.objects.create_user(
            rut="15555555-5", email="tec2@fyag.cl", nombre_completo="Otro Técnico", rol=self.rol_tecnico
        )
        self.consulta = Usuario.objects.create_user(
            rut="17777777-7", email="consulta@fyag.cl", nombre_completo="Auditor", rol=self.rol_consulta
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
        self.categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="FIL-001",
            codigo_barras="7801234500319",
            nombre="Filtro Deshidratador 1/4",
            ubicacion_bodega="Cajón C-08",
            stock_fisico=Decimal("2.00"),
            costo_promedio_pmp=Decimal("15000.00"),
            precio_lista=Decimal("25000.00"),
        )
        self.obra = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            tecnico_responsable=self.tecnico,
            codigo_obra="OB-2026-038",
            nombre_proyecto="Cámara Frigorífica Planta Norte",
            ubicacion_planta="Coihueco",
            tipo_servicio="MANTENCION",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("1200000.00"),
        )
        self.obra_ajena = Obra.objects.create(
            cliente=self.cliente,
            supervisor=self.supervisor,
            tecnico_responsable=self.otro_tecnico,
            codigo_obra="OB-2026-039",
            nombre_proyecto="Obra Otro Técnico",
            ubicacion_planta="Chillán",
            tipo_servicio="PROYECTO",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("800000.00"),
        )

    def _cliente(self, usuario) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=usuario)
        return client

    def test_rn15_mis_obras_y_catalogo_ocultan_costos_y_obras_ajenas(self):
        tec_client = self._cliente(self.tecnico)

        resp_obras = tec_client.get(reverse("terreno-mis-obras"))
        self.assertEqual(resp_obras.status_code, 200)
        obras = resp_obras.json()
        self.assertEqual(len(obras), 1)
        self.assertEqual(obras[0]["code"], "OB-2026-038")
        self.assertNotIn("budget", obras[0])
        self.assertNotIn("actualCost", obras[0])

    def test_rn15_mis_obras_expone_el_tecnico_responsable(self):
        """La PWA muestra "Responsable"; RN-15 oculta costos, no el nombre del técnico."""
        tec_client = self._cliente(self.tecnico)

        obras = tec_client.get(reverse("terreno-mis-obras")).json()

        self.assertEqual(obras[0]["assignedTo"], self.tecnico.nombre_completo)
        self.assertNotIn("budget", obras[0])
        self.assertNotIn("actualCost", obras[0])

        resp_cat = tec_client.get(reverse("terreno-catalogo"), {"code": "7801234500319"})
        self.assertEqual(resp_cat.status_code, 200)
        articulos = resp_cat.json()
        self.assertEqual(len(articulos), 1)
        self.assertNotIn("costo_promedio_pmp", articulos[0])
        self.assertNotIn("precio_lista", articulos[0])
        self.assertNotIn("ultimo_costo_compra", articulos[0])

    def test_cp_int_02_sincronizacion_offline_idempotente_y_discrepancia_rn19(self):
        tec_client = self._cliente(self.tecnico)
        uuid_hoja = str(uuid.uuid4())
        payload = {
            "id_obra": self.obra.pk,
            "uuid_offline_pwa": uuid_hoja,
            "horas_hombre_registradas": "4.50",
            "gps_latitud": "-36.606600",
            "gps_longitud": "-72.103400",
            "checklists": [
                {
                    "tipo_equipo_frigorifico": "COMPRESOR_NH3",
                    "respuestas_botones_json": {
                        "equipo_limpio": "SI",
                        "temperatura_en_rango": "NO",
                        "conexiones_seguras": "FALLA",
                    },
                }
            ],
            # El técnico solicita 5 unidades, pero en bodega solo quedan 2: debe sincronizar con alerta RN-19
            "consumos": [{"id_articulo": self.articulo.pk, "cantidad_utilizada": "5.00"}],
        }

        resp_sync = tec_client.post(reverse("terreno-sync-offline"), payload, format="json")
        self.assertEqual(resp_sync.status_code, 200)
        res = resp_sync.json()["resultados"][0]
        self.assertTrue(res["creada"])
        self.assertEqual(res["discrepancias_stock"], 1)

        # Stock confirmado en bodega NO queda negativo ni se altera con la discrepancia (RN-17 y RN-19)
        self.articulo.refresh_from_db()
        self.obra.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("2.00"))
        self.assertEqual(self.obra.horas_hombre_totales, Decimal("4.50"))
        self.assertTrue(ConsumoMaterial.objects.filter(alerta_discrepancia_stock=True).exists())
        self.assertFalse(Checklist.objects.get().aprobado_operativo)
        self.assertTrue(BitacoraAuditoria.objects.filter(accion="DISCREPANCIA_STOCK_OFFLINE").exists())

        # Reintento con el mismo UUID es idempotente: no duplica hoja ni horas-hombre
        resp_reintento = tec_client.post(reverse("terreno-sync-offline"), payload, format="json")
        self.assertEqual(resp_reintento.status_code, 200)
        self.assertTrue(resp_reintento.json()["resultados"][0]["duplicado_idempotente"])
        self.assertEqual(HojaServicio.objects.count(), 1)
        self.obra.refresh_from_db()
        self.assertEqual(self.obra.horas_hombre_totales, Decimal("4.50"))

        # Bodega puede ver la alerta en /discrepancies/
        bodega_client = self._cliente(self.bodega)
        resp_disc = bodega_client.get(reverse("terreno-discrepancias"))
        self.assertEqual(resp_disc.status_code, 200)
        self.assertEqual(len(resp_disc.json()), 1)

    def test_consumo_en_terreno_libera_stock_comprometido(self):
        """Consumir en obra libera la reserva que cubría esas unidades."""
        self.articulo.stock_comprometido = Decimal("1.00")
        self.articulo.save(update_fields=["stock_comprometido"])
        tec_client = self._cliente(self.tecnico)

        resp = tec_client.post(
            reverse("terreno-sync-offline"),
            {
                "id_obra": self.obra.pk,
                "uuid_offline_pwa": str(uuid.uuid4()),
                "horas_hombre_registradas": "1.00",
                "gps_latitud": "-36.606600",
                "gps_longitud": "-72.103400",
                "checklists": [
                    {
                        "tipo_equipo_frigorifico": "COMPRESOR_NH3",
                        "respuestas_botones_json": {"equipo_limpio": "SI"},
                    }
                ],
                "consumos": [
                    {"id_articulo": self.articulo.pk, "cantidad_utilizada": "1.00"}
                ],
            },
            format="json",
        )

        self.assertEqual(resp.status_code, 200, resp.content)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("1.00"))
        self.assertEqual(self.articulo.stock_comprometido, Decimal("0.00"))

    def _sincronizar_discrepancia(self, cantidad="5.00"):
        """Deja una discrepancia RN-19 real, creada por el flujo offline del técnico."""
        tec_client = self._cliente(self.tecnico)
        resp = tec_client.post(
            reverse("terreno-sync-offline"),
            {
                "id_obra": self.obra.pk,
                "uuid_offline_pwa": str(uuid.uuid4()),
                "horas_hombre_registradas": "1.00",
                "gps_latitud": "-36.606600",
                "gps_longitud": "-72.103400",
                "checklists": [
                    {
                        "tipo_equipo_frigorifico": "COMPRESOR_NH3",
                        "respuestas_botones_json": {"equipo_limpio": "SI"},
                    }
                ],
                "consumos": [
                    {"id_articulo": self.articulo.pk, "cantidad_utilizada": cantidad}
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["resultados"][0]["discrepancias_stock"], 1)
        return ConsumoMaterial.objects.get(alerta_discrepancia_stock=True)

    def _resolver(self, consumo, accion, motivo, usuario=None):
        return self._cliente(usuario or self.bodega).post(
            reverse("terreno-resolver-discrepancia", args=[consumo.pk]),
            {"accion": accion, "motivo": motivo},
            format="json",
        )

    def test_rn19_bodega_registra_el_consumo_real_de_una_discrepancia(self):
        consumo = self._sincronizar_discrepancia("5.00")
        # Llega reposición: ahora hay stock real para respaldar el consumo reportado.
        self.articulo.stock_fisico = Decimal("10.00")
        self.articulo.save(update_fields=["stock_fisico"])
        self.obra.refresh_from_db()
        costo_antes = self.obra.costo_acumulado_real

        resp = self._resolver(
            consumo, "REGISTRAR_CONSUMO", "Se confirmó la salida real del material."
        )

        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["estado_discrepancia"], "REGULARIZADA")
        self.assertEqual(resp.json()["resuelto_por"], "Bodega")

        self.articulo.refresh_from_db()
        self.obra.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("5.00"))
        self.assertEqual(
            self.obra.costo_acumulado_real, costo_antes + Decimal("75000.00")
        )

        consumo.refresh_from_db()
        self.assertIsNotNone(consumo.movimiento_resolucion_id)
        movimiento = MovimientoCardex.objects.get(pk=consumo.movimiento_resolucion_id)
        self.assertEqual(movimiento.tipo_movimiento, "EGRESO_OBRA")
        self.assertEqual(movimiento.cantidad, Decimal("-5.00"))
        self.assertTrue(EgresoObra.objects.filter(movimiento=movimiento).exists())
        self.assertEqual(consumo.usuario_resolucion, self.bodega)
        self.assertTrue(
            BitacoraAuditoria.objects.filter(accion="RESOLVER_DISCREPANCIA_RN19").exists()
        )

    def test_rn19_no_regulariza_si_el_stock_sigue_insuficiente(self):
        consumo = self._sincronizar_discrepancia("5.00")

        resp = self._resolver(consumo, "REGISTRAR_CONSUMO", "Intento sin reposición.")

        self.assertEqual(resp.status_code, 400, resp.content)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("2.00"))
        consumo.refresh_from_db()
        self.assertEqual(consumo.estado_discrepancia, "PENDIENTE")
        self.assertFalse(MovimientoCardex.objects.exists())

    def test_rn19_rechazo_exige_motivo_y_no_toca_el_stock(self):
        consumo = self._sincronizar_discrepancia("5.00")

        sin_motivo = self._resolver(consumo, "RECHAZAR", "   ")
        self.assertEqual(sin_motivo.status_code, 400, sin_motivo.content)

        resp = self._resolver(consumo, "RECHAZAR", "El técnico usó material de su vehículo.")

        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["estado_discrepancia"], "RECHAZADA")
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("2.00"))
        consumo.refresh_from_db()
        self.assertIsNone(consumo.movimiento_resolucion_id)
        self.assertFalse(MovimientoCardex.objects.exists())

        # La resuelta sale de la cola pendiente y queda consultable por estado.
        bodega_client = self._cliente(self.bodega)
        pendientes = bodega_client.get(reverse("terreno-discrepancias"))
        self.assertEqual(pendientes.json(), [])
        historico = bodega_client.get(
            reverse("terreno-discrepancias"), {"estado": "RECHAZADA"}
        )
        self.assertEqual(len(historico.json()), 1)
        self.assertEqual(historico.json()[0]["estado_discrepancia"], "RECHAZADA")

    def test_rn19_no_se_puede_resolver_dos_veces(self):
        consumo = self._sincronizar_discrepancia("5.00")
        primera = self._resolver(consumo, "RECHAZAR", "Reporte duplicado del técnico.")
        self.assertEqual(primera.status_code, 200, primera.content)

        segunda = self._resolver(consumo, "REGISTRAR_CONSUMO", "Segundo intento.")

        self.assertEqual(segunda.status_code, 409, segunda.content)
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="RESOLVER_DISCREPANCIA_RN19").count(), 1
        )

    def test_rn19_el_tecnico_no_puede_resolver_discrepancias(self):
        consumo = self._sincronizar_discrepancia("5.00")

        resp = self._resolver(
            consumo, "RECHAZAR", "Intento del técnico.", usuario=self.tecnico
        )

        self.assertEqual(resp.status_code, 403, resp.content)
        consumo.refresh_from_db()
        self.assertEqual(consumo.estado_discrepancia, "PENDIENTE")


    def test_consumo_normal_no_lleva_estado_de_discrepancia(self):
        """Solo una discrepancia RN-19 tiene estado; el consumo con stock queda en NULL."""
        tec_client = self._cliente(self.tecnico)
        resp = tec_client.post(
            reverse("terreno-hojas"),
            {
                "id_obra": self.obra.pk,
                "horas_hombre_registradas": "1.00",
                "consumos": [{"id_articulo": self.articulo.pk, "cantidad_utilizada": "1.00"}],
            },
            format="json",
        )

        self.assertEqual(resp.status_code, 201, resp.content)
        consumo = ConsumoMaterial.objects.get()
        self.assertFalse(consumo.alerta_discrepancia_stock)
        self.assertIsNone(consumo.estado_discrepancia)

    def test_hoja_online_descuenta_stock_y_evidencia_firma_habilita_cierre_obra(self):
        tec_client = self._cliente(self.tecnico)

        # Online falla si stock es insuficiente (RN-17)
        resp_sin_stock = tec_client.post(
            reverse("terreno-hojas"),
            {
                "id_obra": self.obra.pk,
                "horas_hombre_registradas": "3.00",
                "consumos": [{"id_articulo": self.articulo.pk, "cantidad_utilizada": "5.00"}],
            },
            format="json",
        )
        self.assertEqual(resp_sin_stock.status_code, 400)
        self.assertEqual(HojaServicio.objects.count(), 0)

        # Online válido con 2 unidades descuenta stock y actualiza costo real de la obra
        resp_ok = tec_client.post(
            reverse("terreno-hojas"),
            {
                "id_obra": self.obra.pk,
                "horas_hombre_registradas": "6.00",
                "consumos": [{"id_articulo": self.articulo.pk, "cantidad_utilizada": "2.00"}],
            },
            format="json",
        )
        self.assertEqual(resp_ok.status_code, 201)
        id_hoja = resp_ok.json()["id_hoja_servicio"]

        self.articulo.refresh_from_db()
        self.obra.refresh_from_db()
        self.assertEqual(self.articulo.stock_fisico, Decimal("0.00"))
        self.assertEqual(self.obra.costo_acumulado_real, Decimal("30000.00"))
        self.assertTrue(MovimientoCardex.objects.filter(obra=self.obra, tipo_movimiento="EGRESO_OBRA").exists())

        # Subir archivo falso como FOTO_WEBP es rechazado (OWASP A10)
        url_evidencia = reverse("terreno-subir-evidencia", kwargs={"id_hoja": id_hoja})
        archivo_falso = SimpleUploadedFile("malware.webp", b"not-a-webp-file", content_type="image/webp")
        self.assertEqual(
            tec_client.post(
                url_evidencia,
                {"tipo_evidencia": "FOTO_WEBP", "archivo": archivo_falso},
                format="multipart",
            ).status_code,
            400,
        )

        # Subir firma PNG real con RUT inválido falla y con RUT válido habilita cierre de obra RN-07
        firma_png = SimpleUploadedFile(
            "firma.png", _crear_imagen_bytes("PNG"), content_type="image/png"
        )
        self.assertEqual(
            tec_client.post(
                url_evidencia,
                {
                    "tipo_evidencia": "FIRMA_PNG",
                    "archivo": firma_png,
                    "firmante_nombre": "Carlos Pérez",
                    "firmante_rut": "11111111-9",
                },
                format="multipart",
            ).status_code,
            400,
        )

        firma_png_ok = SimpleUploadedFile(
            "firma_ok.png", _crear_imagen_bytes("PNG"), content_type="image/png"
        )
        resp_firma = tec_client.post(
            url_evidencia,
            {
                "tipo_evidencia": "FIRMA_PNG",
                "archivo": firma_png_ok,
                "firmante_nombre": "Carlos Pérez",
                "firmante_rut": "11111111-1",
            },
            format="multipart",
        )
        self.assertEqual(resp_firma.status_code, 201)
        self.assertEqual(len(resp_firma.json()["hash_sha256_integridad"]), 64)
        self.assertEqual(Evidencia.objects.filter(tipo_evidencia="FIRMA_PNG").count(), 1)
        self.assertTrue(obra_tiene_hoja_firmada(self.obra.pk))

        # Ahora el supervisor puede finalizar la obra de extremo a extremo sin mocks
        sup_client = self._cliente(self.supervisor)
        resp_cierre = sup_client.post(
            reverse("obras-cambiar-estado", kwargs={"id_obra": self.obra.pk}),
            {"status": "FINALIZADA", "reason": "Trabajo completo con firma en terreno"},
            format="json",
        )
        self.assertEqual(resp_cierre.status_code, 200)
        self.assertEqual(resp_cierre.json()["status"], "FINALIZADA")

    def test_aislamiento_horizontal_y_perfil_consulta(self):
        tec_client = self._cliente(self.tecnico)
        self.assertEqual(
            tec_client.post(
                reverse("terreno-hojas"),
                {"id_obra": self.obra_ajena.pk, "horas_hombre_registradas": "1.00"},
                format="json",
            ).status_code,
            403,
        )

        consulta_client = self._cliente(self.consulta)
        self.assertEqual(consulta_client.get(reverse("terreno-hojas")).status_code, 200)
        self.assertEqual(
            consulta_client.post(
                reverse("terreno-hojas"),
                {"id_obra": self.obra.pk, "horas_hombre_registradas": "1.00"},
                format="json",
            ).status_code,
            403,
        )
