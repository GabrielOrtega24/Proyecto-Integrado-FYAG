"""Contrato de CU-12: comprobante PDF de la hoja de servicio firmada y su despacho.

Cubre descarga del comprobante (solo hojas firmadas), aislamiento por rol y
técnico, envío a cliente y Finanzas al subir la firma, tolerancia a fallos de
correo y escape de texto libre en el PDF.
"""

import io
import shutil
import tempfile
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from app_auth.models import Rol, Usuario
from app_auth.permissions import (
    ROL_ADMIN_GENERAL,
    ROL_BODEGA,
    ROL_CONSULTA,
    ROL_FINANZAS,
    ROL_SUPERVISOR,
    ROL_TECNICO,
)
from app_maestros.models import Articulo, Categoria, Cliente
from app_obras.models import Obra

from .models import Checklist, ConsumoMaterial, Evidencia, HojaServicio


def _imagen_bytes(formato: str, size=(64, 64)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color=(20, 80, 120)).save(buffer, format=formato)
    return buffer.getvalue()


TEST_MEDIA_DIR = tempfile.mkdtemp(prefix="fyag_test_media_cu12_")


@override_settings(
    MEDIA_ROOT=TEST_MEDIA_DIR,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ComprobanteHojaTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA_DIR, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        cls.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        cls.rol_finanzas = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        cls.rol_bodega = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        cls.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        cls.rol_tecnico = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=3)
        cls.rol_consulta = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        cls.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin", rol=cls.rol_admin
        )
        cls.finanzas = Usuario.objects.create_user(
            rut="12345678-5", email="finanzas@fyag.cl", nombre_completo="Finanzas", rol=cls.rol_finanzas
        )
        cls.bodega = Usuario.objects.create_user(
            rut="13333333-3", email="bodega@fyag.cl", nombre_completo="Bodega", rol=cls.rol_bodega
        )
        cls.supervisor = Usuario.objects.create_user(
            rut="14444444-4", email="sup@fyag.cl", nombre_completo="Supervisor", rol=cls.rol_sup
        )
        cls.tecnico = Usuario.objects.create_user(
            rut="16666666-6", email="tec@fyag.cl", nombre_completo="Jorge Muñoz", rol=cls.rol_tecnico
        )
        cls.otro_tecnico = Usuario.objects.create_user(
            rut="15555555-5", email="tec2@fyag.cl", nombre_completo="Otro Técnico", rol=cls.rol_tecnico
        )
        cls.consulta = Usuario.objects.create_user(
            rut="22222222-2", email="auditor@fyag.cl", nombre_completo="Auditor", rol=cls.rol_consulta
        )

        cls.cliente = Cliente.objects.create(
            rut="81111222-6",
            razon_social="Cliente Frío SpA",
            giro="Agroindustrial",
            direccion="Camino 1",
            region="Ñuble",
            comuna="Chillán",
            ciudad="Chillán",
            representante_legal_nombre="Ana Pérez",
            representante_legal_rut="12345678-5",
        )
        cls.obra = Obra.objects.create(
            cliente=cls.cliente,
            supervisor=cls.supervisor,
            tecnico_responsable=cls.tecnico,
            codigo_obra="OB-CU12-01",
            nombre_proyecto="Mantención cámara",
            ubicacion_planta="Chillán",
            tipo_servicio="MANTENCION",
            estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("1000.00"),
        )
        cls.hoja = HojaServicio.objects.create(obra=cls.obra, tecnico=cls.tecnico)
        categoria = Categoria.objects.create(nombre="Repuestos", codigo_prefijo="REP")
        articulo = Articulo.objects.create(
            categoria=categoria, codigo_sku="REP-01", nombre="Filtro",
            ubicacion_bodega="A-1", stock_fisico=Decimal("10.00"),
        )
        ConsumoMaterial.objects.create(
            hoja_servicio=cls.hoja, articulo=articulo, cantidad_utilizada=Decimal("2.00")
        )
        Checklist.objects.create(
            hoja_servicio=cls.hoja, tipo_equipo_frigorifico="Cámara 1",
            respuestas_botones_json={"luz": "SI"}, aprobado_operativo=True,
        )

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.tecnico)
        self.url_pdf = reverse("terreno-hoja-comprobante", args=[self.hoja.pk])
        self.url_evidencia = reverse("terreno-subir-evidencia", args=[self.hoja.pk])
        mail.outbox = []

    def _firmar(self, **extra):
        datos = {
            "tipo_evidencia": "FIRMA_PNG",
            "archivo": SimpleUploadedFile(
                "firma.png", _imagen_bytes("PNG"), content_type="image/png"
            ),
            "firmante_nombre": "Ana Pérez",
            "firmante_rut": "12345678-5",
        }
        datos.update(extra)
        return self.api.post(self.url_evidencia, datos, format="multipart")

    def test_descarga_pdf_firmado(self):
        self._firmar()
        self.api.force_authenticate(user=self.tecnico)
        respuesta = self.api.get(self.url_pdf)
        self.assertEqual(respuesta.status_code, 200, respuesta.content[:200])
        self.assertEqual(respuesta["Content-Type"], "application/pdf")
        self.assertIn("attachment", respuesta["Content-Disposition"])
        self.assertTrue(respuesta.content.startswith(b"%PDF"))
        self.assertIn(b"%%EOF", respuesta.content[-2048:])

    def test_descarga_rechazada_sin_firma(self):
        respuesta = self.api.get(self.url_pdf)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("firma", str(respuesta.data).lower())

    def test_tecnico_no_descarga_hoja_ajena(self):
        self._firmar()
        self.api.force_authenticate(user=self.otro_tecnico)
        self.assertEqual(self.api.get(self.url_pdf).status_code, 403)

    def test_consulta_descarga_y_bodega_no(self):
        self._firmar()
        self.api.force_authenticate(user=self.consulta)
        self.assertEqual(self.api.get(self.url_pdf).status_code, 200)
        self.api.force_authenticate(user=self.bodega)
        self.assertEqual(self.api.get(self.url_pdf).status_code, 403)
        self.api.force_authenticate(user=self.supervisor)
        self.assertEqual(self.api.get(self.url_pdf).status_code, 200)
        anonimo = APIClient()
        self.assertEqual(anonimo.get(self.url_pdf).status_code, 401)

    def test_firma_envia_comprobante_a_cliente_y_finanzas(self):
        respuesta = self._firmar(email_cliente="contacto@clientefrio.cl")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(len(mail.outbox), 2)
        destinatarios = {destino for correo in mail.outbox for destino in correo.to}
        self.assertEqual(destinatarios, {"contacto@clientefrio.cl", "finanzas@fyag.cl"})
        adjunto_nombre, adjunto_contenido, adjunto_mime = mail.outbox[0].attachments[0]
        self.assertTrue(adjunto_nombre.endswith(".pdf"))
        self.assertEqual(adjunto_mime, "application/pdf")
        self.assertTrue(adjunto_contenido.startswith(b"%PDF"))
        self.assertIn("Comprobante", mail.outbox[0].subject)

    def test_firma_sin_email_cliente_envia_solo_finanzas(self):
        respuesta = self._firmar()
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["finanzas@fyag.cl"])

    def test_firma_no_falla_si_el_correo_falla(self):
        from unittest import mock

        from app_terreno import comprobante

        with mock.patch.object(
            comprobante.EmailMessage, "send", side_effect=RuntimeError("SMTP caído")
        ):
            respuesta = self._firmar(email_cliente="contacto@clientefrio.cl")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(
            Evidencia.objects.filter(hoja_servicio=self.hoja, tipo_evidencia="FIRMA_PNG").count(),
            1,
        )

    def test_foto_webp_no_envia_correo(self):
        respuesta = self.api.post(
            self.url_evidencia,
            {
                "tipo_evidencia": "FOTO_WEBP",
                "s3_object_key_uri": "obras/OB-CU12-01/foto.webp",
                "hash_sha256_integridad": "a" * 64,
                "peso_kb": 120,
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(len(mail.outbox), 0)

    def test_pdf_escapa_texto_libre_con_markup(self):
        self.obra.nombre_proyecto = "Obra <A> & Cia"
        self.obra.save(update_fields=["nombre_proyecto"])
        self._firmar()
        respuesta = self.api.get(self.url_pdf)
        self.assertEqual(respuesta.status_code, 200, respuesta.content[:200])
        self.assertTrue(respuesta.content.startswith(b"%PDF"))
