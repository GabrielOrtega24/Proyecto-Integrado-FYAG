"""Regresión CU-12 derivada de la verificación independiente.

Cubre aislamiento por rol y obra, validación del correo del cliente (incluida
inyección de cabeceras), deduplicación y filtrado de destinatarios de Finanzas,
tolerancia a fallos de PDF y correo, y generación del PDF con datos incompletos.
"""

import io
import shutil
import tempfile
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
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
from app_maestros.models import Cliente
from app_obras.models import Obra

from .models import Evidencia, HojaServicio


def _png(size=(64, 64)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color=(10, 200, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


PROBE_MEDIA = tempfile.mkdtemp(prefix="fyag_probe_cu12_")


@override_settings(
    MEDIA_ROOT=PROBE_MEDIA,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ComprobanteVerificacionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(PROBE_MEDIA, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        cls.rol_admin = Rol.objects.create(nombre_rol=ROL_ADMIN_GENERAL, nivel_acceso=10)
        cls.rol_fin = Rol.objects.create(nombre_rol=ROL_FINANZAS, nivel_acceso=8)
        cls.rol_bod = Rol.objects.create(nombre_rol=ROL_BODEGA, nivel_acceso=7)
        cls.rol_sup = Rol.objects.create(nombre_rol=ROL_SUPERVISOR, nivel_acceso=6)
        cls.rol_tec = Rol.objects.create(nombre_rol=ROL_TECNICO, nivel_acceso=3)
        cls.rol_con = Rol.objects.create(nombre_rol=ROL_CONSULTA, nivel_acceso=2)

        cls.admin = Usuario.objects.create_user(
            rut="11111111-1", email="admin@fyag.cl", nombre_completo="Admin", rol=cls.rol_admin
        )
        cls.fin = Usuario.objects.create_user(
            rut="12345678-5", email="finanzas@fyag.cl", nombre_completo="Fin", rol=cls.rol_fin
        )
        cls.bod = Usuario.objects.create_user(
            rut="13333333-3", email="bod@fyag.cl", nombre_completo="Bod", rol=cls.rol_bod
        )
        cls.sup = Usuario.objects.create_user(
            rut="14444444-4", email="sup@fyag.cl", nombre_completo="Sup", rol=cls.rol_sup
        )
        cls.sup2 = Usuario.objects.create_user(
            rut="14444445-5", email="sup2@fyag.cl", nombre_completo="Sup2", rol=cls.rol_sup
        )
        cls.tec = Usuario.objects.create_user(
            rut="16666666-6", email="tec@fyag.cl", nombre_completo="Tec", rol=cls.rol_tec
        )
        cls.tec2 = Usuario.objects.create_user(
            rut="15555555-5", email="tec2@fyag.cl", nombre_completo="Tec2", rol=cls.rol_tec
        )
        cls.con = Usuario.objects.create_user(
            rut="22222222-2", email="con@fyag.cl", nombre_completo="Con", rol=cls.rol_con
        )

        cls.cli = Cliente.objects.create(
            rut="81111222-6", razon_social="Cli SpA", giro="x", direccion="x",
            region="x", comuna="x", ciudad="x", representante_legal_nombre="A",
            representante_legal_rut="12345678-5",
        )
        cls.obra = Obra.objects.create(
            cliente=cls.cli, supervisor=cls.sup, tecnico_responsable=cls.tec,
            codigo_obra="OB-P1", nombre_proyecto="P1", ubicacion_planta="x",
            tipo_servicio="MANTENCION", estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("100.00"),
        )
        cls.obra2 = Obra.objects.create(
            cliente=cls.cli, supervisor=cls.sup2, tecnico_responsable=cls.tec2,
            codigo_obra="OB-P2", nombre_proyecto="P2", ubicacion_planta="x",
            tipo_servicio="MANTENCION", estado_actual="EN_PROCESO",
            presupuesto_asignado=Decimal("100.00"),
        )
        cls.hoja = HojaServicio.objects.create(obra=cls.obra, tecnico=cls.tec)
        cls.hoja2 = HojaServicio.objects.create(obra=cls.obra2, tecnico=cls.tec2)

    def setUp(self):
        self.api = APIClient()
        mail.outbox = []

    def _firmar(self, hoja, user, **extra):
        self.api.force_authenticate(user=user)
        datos = {
            "tipo_evidencia": "FIRMA_PNG",
            "archivo": SimpleUploadedFile("f.png", _png(), content_type="image/png"),
            "firmante_nombre": "Ana",
            "firmante_rut": "12345678-5",
        }
        datos.update(extra)
        return self.api.post(
            f"/api/v1/field/sheets/{hoja.pk}/evidence/", datos, format="multipart"
        )

    def _get(self, hoja, user):
        self.api.force_authenticate(user=user)
        return self.api.get(f"/api/v1/field/sheets/{hoja.pk}/receipt/")

    def test_supervisor_otra_obra_403(self):
        self._firmar(self.hoja2, self.tec2)
        self.assertEqual(self._get(self.hoja2, self.sup).status_code, 403)

    def test_admin_descarga_ajena_200(self):
        self._firmar(self.hoja, self.tec)
        respuesta = self._get(self.hoja, self.admin)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

    def test_inexistente_404(self):
        self.api.force_authenticate(user=self.tec)
        self.assertEqual(
            self.api.get("/api/v1/field/sheets/999999/receipt/").status_code, 404
        )

    def test_consulta_descarga_hoja_no_suya(self):
        self._firmar(self.hoja, self.tec)
        self.assertEqual(self._get(self.hoja, self.con).status_code, 200)

    def test_otro_tecnico_no_subefirma_ajena(self):
        respuesta = self._firmar(self.hoja, self.tec2, email_cliente="cli@x.cl")
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Evidencia.objects.filter(hoja_servicio=self.hoja).count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_invalido_400_sin_evidencia_ni_correo(self):
        respuesta = self._firmar(self.hoja, self.tec, email_cliente="no-es-un-correo")
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(Evidencia.objects.filter(hoja_servicio=self.hoja).count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_header_injection_rechazado(self):
        respuesta = self._firmar(
            self.hoja, self.tec, email_cliente="a@b.cl\r\nBcc: evil@x.cl"
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(Evidencia.objects.filter(hoja_servicio=self.hoja).count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_cliente_igual_finanzas_dedup(self):
        respuesta = self._firmar(self.hoja, self.tec, email_cliente="finanzas@fyag.cl")
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["finanzas@fyag.cl"])

    def test_finanzas_inactivo_no_recibe(self):
        self.fin.activo = False
        self.fin.save(update_fields=["activo"])
        respuesta = self._firmar(self.hoja, self.tec)
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(len(mail.outbox), 0)

    def test_finanzas_rol_inactivo_no_recibe(self):
        self.rol_fin.activo = False
        self.rol_fin.save(update_fields=["activo"])
        respuesta = self._firmar(self.hoja, self.tec)
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(len(mail.outbox), 0)

    def test_foto_con_email_cliente_no_envia(self):
        self.api.force_authenticate(user=self.tec)
        respuesta = self.api.post(
            f"/api/v1/field/sheets/{self.hoja.pk}/evidence/",
            {
                "tipo_evidencia": "FOTO_WEBP",
                "s3_object_key_uri": "obras/OB-P1/f.webp",
                "hash_sha256_integridad": "b" * 64,
                "peso_kb": 100,
                "email_cliente": "cli@x.cl",
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(len(mail.outbox), 0)

    def test_pdf_failure_no_aborta_evidencia(self):
        from app_terreno import comprobante

        with mock.patch.object(
            comprobante, "generar_comprobante_pdf", side_effect=RuntimeError("pdf roto")
        ):
            respuesta = self._firmar(self.hoja, self.tec, email_cliente="cli@x.cl")
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(
            Evidencia.objects.filter(
                hoja_servicio=self.hoja, tipo_evidencia="FIRMA_PNG"
            ).count(),
            1,
        )

    def test_hoja_sin_consumos_checklists_genera_pdf(self):
        self._firmar(self.hoja, self.tec)
        respuesta = self._get(self.hoja, self.tec)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

    def test_firma_archivo_ausente_no_emite_comprobante(self):
        self.api.force_authenticate(user=self.tec)
        respuesta = self.api.post(
            f"/api/v1/field/sheets/{self.hoja.pk}/evidence/",
            {
                "tipo_evidencia": "FIRMA_PNG",
                "s3_object_key_uri": "nope/missing.png",
                "hash_sha256_integridad": "a" * 64,
                "peso_kb": 1,
                "firmante_nombre": "Ana",
                "firmante_rut": "12345678-5",
                "email_cliente": "cliente@example.test",
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self._get(self.hoja, self.tec).status_code, 400)

    def test_descarga_rechaza_firma_con_hash_distinto(self):
        self.assertEqual(self._firmar(self.hoja, self.tec).status_code, 201)
        self.hoja.evidencias.update(hash_sha256_integridad="a" * 64)
        respuesta = self._get(self.hoja, self.tec)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("no coincide", str(respuesta.data))

    def test_firma_seed_empaquetada_valida_hash_y_emite_pdf(self):
        import hashlib
        from . import comprobante

        contenido = comprobante.FIRMA_SEED_RUTA.read_bytes()
        evidencia = Evidencia.objects.create(
            hoja_servicio=self.hoja,
            tipo_evidencia="FIRMA_PNG",
            s3_object_key_uri="obras/2026/OB-2026-038/firma_cliente.png",
            hash_sha256_integridad=hashlib.sha256(contenido).hexdigest(),
            peso_kb=3,
            firmante_nombre="Felipe Lagos",
            firmante_rut="19234567-7",
        )
        respuesta = self._get(self.hoja, self.admin)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

        evidencia.hash_sha256_integridad = "b" * 64
        evidencia.save(update_fields=["hash_sha256_integridad"])
        respuesta = self._get(self.hoja, self.admin)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("no coincide", str(respuesta.data))

    def test_firma_seed_legacy_sintetica_se_verifica_con_png_empaquetado(self):
        from . import comprobante

        Evidencia.objects.create(
            hoja_servicio=self.hoja,
            tipo_evidencia="FIRMA_PNG",
            s3_object_key_uri=comprobante.FIRMA_SEED_URI_LEGACY,
            hash_sha256_integridad=comprobante.FIRMA_SEED_HASH_LEGACY,
            peso_kb=42,
            firmante_nombre="Felipe Lagos",
            firmante_rut="19234567-7",
        )
        respuesta = self._get(self.hoja, self.admin)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

    def test_pdf_markup_escapado_no_rompe(self):
        self.obra.nombre_proyecto = "<b>X</b> & Cia <i>"
        self.obra.save(update_fields=["nombre_proyecto"])
        self._firmar(self.hoja, self.tec)
        respuesta = self._get(self.hoja, self.tec)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))
