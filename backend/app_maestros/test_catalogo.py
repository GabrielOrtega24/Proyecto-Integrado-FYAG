"""Contrato de CU-04: gestión del catálogo (artículos y categorías).

Cubre alta y edición de artículos, stock crítico y ubicación, bloqueo de
escritura directa sobre el stock (RN-12/RN-14), inactivación lógica, CRUD de
categorías, unicidad, auditoría inmutable y matriz RBAC.
"""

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
    ROL_SUPERVISOR,
    ROL_TECNICO,
)

from .models import Articulo, Categoria


class CatalogoBaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = cls.crear_usuario(ROL_ADMIN_GENERAL, "11111111-1")
        cls.bodega = cls.crear_usuario(ROL_BODEGA, "13456789-9")
        cls.finanzas = cls.crear_usuario(ROL_FINANZAS, "12345678-5")
        cls.supervisor = cls.crear_usuario(ROL_SUPERVISOR, "15555555-5")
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
        self.items = reverse("inventario-articulos")
        self.categorias = reverse("inventario-categorias")
        self.categoria = Categoria.objects.create(
            nombre="Repuestos", codigo_prefijo="REP"
        )
        self.articulo = Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="REP-001",
            nombre="Filtro de aceite",
            ubicacion_bodega="A-1",
            stock_fisico=Decimal("10.00"),
            stock_minimo_critico=Decimal("2.00"),
        )

    def detalle_articulo(self, pk):
        return reverse("inventario-articulo", args=[pk])

    def detalle_categoria(self, pk):
        return reverse("inventario-categoria", args=[pk])


class ArticuloTests(CatalogoBaseTests):
    def test_listado_expone_disponible_y_estado_de_stock(self):
        """El frontend no recalcula el semáforo: el backend entrega la medida y el estado."""
        Articulo.objects.create(
            categoria=self.categoria,
            codigo_sku="REP-RESERVADO",
            nombre="Artículo reservado",
            ubicacion_bodega="A-2",
            stock_fisico=Decimal("10.00"),
            stock_comprometido=Decimal("8.00"),
            stock_minimo_critico=Decimal("5.00"),
        )

        respuesta = self.api.get(self.items)

        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        filas = {fila["sku"]: fila for fila in respuesta.data}
        self.assertEqual(Decimal(str(filas["REP-RESERVADO"]["stockDisponible"])), Decimal("2.00"))
        self.assertEqual(filas["REP-RESERVADO"]["stockStatus"], "CRITICAL")
        self.assertEqual(Decimal(str(filas["REP-001"]["stockDisponible"])), Decimal("10.00"))
        self.assertEqual(filas["REP-001"]["stockStatus"], "OK")

    def test_edicion_de_ficha_no_reescribe_stock_desde_una_lectura_anterior(self):
        from .inventario import ArticuloInventarioSerializer

        serializer = ArticuloInventarioSerializer(
            self.articulo, data={"location": "B-2"}, partial=True,
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        Articulo.objects.filter(pk=self.articulo.pk).update(stock_fisico=Decimal("8.00"))

        serializer.save()

        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.ubicacion_bodega, "B-2")
        self.assertEqual(self.articulo.stock_fisico, Decimal("8.00"))

    def test_crear_y_editar_articulo_con_auditoria(self):
        alta = self.api.post(
            self.items,
            {
                "sku": "REP-002",
                "name": "Correa",
                "categoryId": self.categoria.pk,
                "minimumStock": "3.50",
                "unit": "UN",
                "location": "B-2",
            },
            format="json",
        )
        self.assertEqual(alta.status_code, 201, alta.data)
        articulo_id = Articulo.objects.get(codigo_sku="REP-002").pk

        detalle = self.api.get(self.detalle_articulo(articulo_id))
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.data["name"], "Correa")
        self.assertEqual(detalle.data["category"], "Repuestos")
        self.assertEqual(Decimal(str(detalle.data["minimumStock"])), Decimal("3.50"))

        edicion = self.api.patch(
            self.detalle_articulo(articulo_id),
            {"name": "Correa dentada", "minimumStock": "5.00", "location": "C-3"},
            format="json",
        )
        self.assertEqual(edicion.status_code, 200, edicion.data)
        self.assertEqual(edicion.data["name"], "Correa dentada")
        self.assertEqual(Articulo.objects.get(pk=articulo_id).ubicacion_bodega, "C-3")

        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="CREAR_ARTICULO").count(), 1
        )
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="EDITAR_ARTICULO").count(), 1
        )

    def test_edicion_no_puede_alterar_stock_ni_valorizacion(self):
        self.api.patch(
            self.detalle_articulo(self.articulo.pk),
            {
                "stock": "999.00",
                "stock_fisico": "999.00",
                "precio_lista": "1.00",
                "costo_promedio_pmp": "1.00",
                "name": "Filtro de aceite",
            },
            format="json",
        )
        articulo = Articulo.objects.get(pk=self.articulo.pk)
        self.assertEqual(articulo.stock_fisico, Decimal("10.00"))
        self.assertEqual(articulo.precio_lista, Decimal("0.00"))
        self.assertEqual(articulo.costo_promedio_pmp, Decimal("0.00"))

    def test_alta_no_acepta_stock_inicial(self):
        alta = self.api.post(
            self.items,
            {
                "sku": "REP-003",
                "name": "Buje",
                "categoryId": self.categoria.pk,
                "minimumStock": "1.00",
                "unit": "UN",
                "location": "A-9",
                "stock": "500.00",
            },
            format="json",
        )
        self.assertEqual(alta.status_code, 201, alta.data)
        creado = Articulo.objects.get(codigo_sku="REP-003")
        self.assertEqual(creado.stock_fisico, Decimal("0.00"))

    def test_sku_duplicado_devuelve_400(self):
        repetida = self.api.post(
            self.items,
            {
                "sku": "REP-001",
                "name": "Otro",
                "categoryId": self.categoria.pk,
                "minimumStock": "1.00",
                "unit": "UN",
                "location": "A-1",
            },
            format="json",
        )
        self.assertEqual(repetida.status_code, 400)
        self.assertIn("sku", repetida.data)

    def test_inactivar_y_reactivar_articulo(self):
        baja = self.api.patch(
            self.detalle_articulo(self.articulo.pk), {"active": False}, format="json"
        )
        self.assertEqual(baja.status_code, 200, baja.data)
        self.assertFalse(Articulo.objects.get(pk=self.articulo.pk).activo)
        listado = self.api.get(self.items).data
        self.assertNotIn("REP-001", [fila["sku"] for fila in listado])
        self.assertEqual(self.api.get(self.detalle_articulo(self.articulo.pk)).status_code, 200)

        reactivar = self.api.patch(
            self.detalle_articulo(self.articulo.pk), {"active": True}, format="json"
        )
        self.assertEqual(reactivar.status_code, 200)
        self.assertTrue(Articulo.objects.get(pk=self.articulo.pk).activo)

    def test_no_puede_asignar_categoria_inactiva(self):
        self.categoria.activo = False
        self.categoria.save(update_fields=["activo"])
        respuesta = self.api.post(
            self.items,
            {
                "sku": "REP-004",
                "name": "Sin categoria",
                "categoryId": self.categoria.pk,
                "minimumStock": "1.00",
                "unit": "UN",
                "location": "A-1",
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("categoryId", respuesta.data)


class CategoriaTests(CatalogoBaseTests):
    def test_crear_y_editar_categoria_con_auditoria(self):
        alta = self.api.post(
            self.categorias,
            {"name": "Insumos", "codigoPrefijo": "INS", "descripcion": "Consumibles"},
            format="json",
        )
        self.assertEqual(alta.status_code, 201, alta.data)
        categoria_id = Categoria.objects.get(nombre="Insumos").pk

        detalle = self.api.get(self.detalle_categoria(categoria_id))
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.data["codigoPrefijo"], "INS")

        edicion = self.api.patch(
            self.detalle_categoria(categoria_id),
            {"descripcion": "Consumibles de bodega", "active": False},
            format="json",
        )
        self.assertEqual(edicion.status_code, 200, edicion.data)
        self.assertFalse(Categoria.objects.get(pk=categoria_id).activo)

        nombres = [fila["name"] for fila in self.api.get(self.categorias).data]
        self.assertNotIn("Insumos", nombres)

        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="CREAR_CATEGORIA").count(), 1
        )
        self.assertEqual(
            BitacoraAuditoria.objects.filter(accion="EDITAR_CATEGORIA").count(), 1
        )

    def test_nombre_y_prefijo_unicos(self):
        por_nombre = self.api.post(
            self.categorias,
            {"name": "Repuestos", "codigoPrefijo": "RPP"},
            format="json",
        )
        self.assertEqual(por_nombre.status_code, 400)
        self.assertIn("name", por_nombre.data)

        por_prefijo = self.api.post(
            self.categorias,
            {"name": "Otra", "codigoPrefijo": "REP"},
            format="json",
        )
        self.assertEqual(por_prefijo.status_code, 400)
        self.assertIn("codigoPrefijo", por_prefijo.data)

    def test_prefijo_es_obligatorio(self):
        respuesta = self.api.post(self.categorias, {"name": "Sin prefijo"}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("codigoPrefijo", respuesta.data)


class CatalogoPermisosTests(CatalogoBaseTests):
    def test_lectura_para_cuatro_roles_y_escritura_solo_admin_y_bodega(self):
        for usuario in (self.admin, self.bodega, self.finanzas, self.supervisor):
            self.api.force_authenticate(user=usuario)
            self.assertEqual(self.api.get(self.items).status_code, 200, usuario.rol.nombre_rol)
            self.assertEqual(self.api.get(self.categorias).status_code, 200)

        for usuario in (self.finanzas, self.supervisor):
            self.api.force_authenticate(user=usuario)
            self.assertEqual(
                self.api.patch(
                    self.detalle_articulo(self.articulo.pk), {"name": "X"}, format="json"
                ).status_code,
                403,
            )
            self.assertEqual(
                self.api.post(
                    self.categorias, {"name": "X", "codigoPrefijo": "XXX"}, format="json"
                ).status_code,
                403,
            )

        self.api.force_authenticate(user=self.tecnico)
        self.assertEqual(self.api.get(self.items).status_code, 403)
        self.assertEqual(self.api.get(self.categorias).status_code, 403)

    def test_delete_prohibido_y_anonimo_rechazado(self):
        self.api.force_authenticate(user=self.admin)
        self.assertEqual(
            self.api.delete(self.detalle_articulo(self.articulo.pk)).status_code, 403
        )
        self.assertEqual(
            self.api.delete(self.detalle_categoria(self.categoria.pk)).status_code, 403
        )
        anonimo = APIClient()
        self.assertEqual(anonimo.get(self.items).status_code, 401)
        self.assertEqual(anonimo.patch(self.detalle_articulo(self.articulo.pk), {}).status_code, 401)
