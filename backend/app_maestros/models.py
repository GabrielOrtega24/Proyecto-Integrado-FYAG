"""Modelos ORM maestros mapeados a PostgreSQL 16 (Anexo C: ubicación y representante legal)."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone


class Categoria(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=80, unique=True)
    codigo_prefijo = models.CharField(max_length=10, unique=True)
    descripcion = models.CharField(max_length=200, blank=True, null=True)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "categorias"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return self.nombre


class Articulo(models.Model):
    id_articulo = models.AutoField(primary_key=True)
    categoria = models.ForeignKey(
        Categoria, on_delete=models.RESTRICT, db_column="id_categoria", related_name="articulos"
    )
    codigo_sku = models.CharField(max_length=50, unique=True)
    codigo_barras = models.CharField(max_length=80, unique=True, blank=True, null=True)
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True, null=True)
    unidad_medida = models.CharField(max_length=20, default="UN")
    sector_bodega = models.CharField(max_length=40, default="BODEGA_CENTRAL")
    ubicacion_bodega = models.CharField(max_length=60)
    stock_fisico = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    stock_comprometido = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    stock_minimo_critico = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1.00"))
    ultimo_costo_compra = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    costo_promedio_pmp = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    precio_lista = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    fecha_ultima_actualizacion_precio = models.DateTimeField(blank=True, null=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "articulos"
        managed = getattr(settings, "TESTING", False)

    @property
    def stock_disponible(self) -> Decimal:
        return self.stock_fisico - self.stock_comprometido

    # Una unidad de margen sobre el mínimo: `stock_fisico` apenas por encima
    # del mínimo sigue siendo una alerta de reposición.
    FACTOR_STOCK_BAJO = Decimal("1.5")

    @property
    def estado_stock(self) -> str:
        """Semáforo de stock medido sobre el disponible (RN-17), no sobre el físico.

        Lo comprometido ya está reservado: contarlo como disponible reporta como
        sano un artículo que en realidad no puede despacharse.
        """
        minimo = (
            self.stock_minimo_critico
            if self.stock_minimo_critico is not None
            else Decimal("0.00")
        )
        disponible = self.stock_disponible
        if disponible <= minimo:
            return "CRITICAL"
        if disponible <= minimo * self.FACTOR_STOCK_BAJO:
            return "LOW"
        return "OK"

    def __str__(self) -> str:
        return f"{self.codigo_sku} - {self.nombre}"


class Cliente(models.Model):
    id_cliente = models.AutoField(primary_key=True)
    rut = models.CharField(max_length=12, unique=True)
    razon_social = models.CharField(max_length=150)
    giro = models.CharField(max_length=120)
    direccion = models.CharField(max_length=200)
    region = models.CharField(max_length=80)
    comuna = models.CharField(max_length=80)
    ciudad = models.CharField(max_length=80)
    representante_legal_nombre = models.CharField(max_length=150)
    representante_legal_rut = models.CharField(max_length=12)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "clientes"
        managed = getattr(settings, "TESTING", False)

    def __str__(self) -> str:
        return f"{self.razon_social} ({self.rut})"


class Proveedor(models.Model):
    id_proveedor = models.AutoField(primary_key=True)
    rut = models.CharField(max_length=12, unique=True)
    razon_social = models.CharField(max_length=150)
    giro = models.CharField(max_length=120)
    direccion = models.CharField(max_length=200)
    region = models.CharField(max_length=80)
    comuna = models.CharField(max_length=80)
    ciudad = models.CharField(max_length=80)
    telefono = models.CharField(max_length=30, blank=True, null=True)
    banco = models.CharField(max_length=80, blank=True, null=True)
    tipo_cuenta = models.CharField(max_length=40, blank=True, null=True)
    numero_cuenta = models.CharField(max_length=50, blank=True, null=True)
    email_pagos = models.EmailField(max_length=120, blank=True, null=True)
    plazo_credito_dias = models.PositiveSmallIntegerField(default=30)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "proveedores"
        managed = getattr(settings, "TESTING", False)



class Contacto(models.Model):
    TIPOS_CONTACTO = [(tipo, tipo) for tipo in ("COMERCIAL", "PROYECTOS", "FINANZAS", "OTRO")]

    id_contacto = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        Cliente, db_column="id_cliente", on_delete=models.PROTECT, null=True, blank=True,
    )
    proveedor = models.ForeignKey(
        Proveedor, db_column="id_proveedor", on_delete=models.PROTECT, null=True, blank=True,
    )
    tipo_contacto = models.CharField(max_length=40, choices=TIPOS_CONTACTO)
    nombre_contacto = models.CharField(max_length=120)
    rut_contacto = models.CharField(max_length=12, null=True, blank=True)
    cargo = models.CharField(max_length=80)
    email = models.EmailField(max_length=120)
    telefono = models.CharField(max_length=30, null=True, blank=True)
    es_principal = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "contactos"
        managed = getattr(settings, "TESTING", False)
