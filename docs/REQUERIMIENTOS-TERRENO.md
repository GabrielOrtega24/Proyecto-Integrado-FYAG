# Requerimientos de terreno → cotización

> Módulo backend que cubre el punto 3 del levantamiento: una necesidad detectada
> en terreno se registra, se revisa y se convierte en cotización.
>
> Estado: **backend completo y probado**. Sin interfaz todavía.

## 1. Problema que resuelve

Antes de este módulo, el circuito comercial empezaba en Administración: alguien
creaba un `presupuesto` a mano. Lo que el técnico detectaba en terreno (un
equipo que hay que cambiar, una ampliación que el cliente pidió, una falla que
requiere repuesto) **no tenía dónde registrarse**. Se perdía en un mensaje de
WhatsApp o en la memoria de quien lo escuchó.

El flujo ahora es:

```
Técnico detecta la necesidad
        │
        ▼
POST /field/requirements/          estado PENDIENTE
        │
        ├── Admin/Finanzas cotiza ──► POST .../quote/    estado COTIZADO
        │                                   └── crea Presupuesto en BORRADOR
        │
        └── Admin/Finanzas rechaza ─► POST .../reject/   estado RECHAZADO
                                            └── motivo obligatorio
```

**Cotización = `presupuestos`.** No se creó una entidad nueva para la cotización:
el presupuesto existente (CU-10) es la cotización, y el requerimiento guarda el
vínculo con el presupuesto que generó. Aprobar ese presupuesto sigue sin crear
una obra automáticamente, tal como está documentado en `app_presupuestos/models.py`.

## 2. Modelo de datos

Tabla `requerimientos_terreno` (script `database/09_requerimientos_terreno.sql`):

| Columna | Tipo | Notas |
|---|---|---|
| `id_requerimiento` | SERIAL | PK |
| `id_cliente` | INTEGER NOT NULL | FK `clientes`; el levantamiento siempre tiene cliente |
| `id_obra` | INTEGER NULL | FK `obras`; opcional (puede ser una oportunidad nueva) |
| `id_usuario_solicitante` | INTEGER NOT NULL | FK `usuarios`; quién lo levantó |
| `titulo` | VARCHAR(120) NOT NULL | resumen de la necesidad |
| `descripcion` | TEXT NOT NULL | detalle |
| `prioridad` | VARCHAR(10) | `BAJA` / `MEDIA` / `ALTA`, default `MEDIA` |
| `monto_estimado` | NUMERIC(14,2) NULL | referencia del técnico, no es la cotización |
| `estado` | VARCHAR(20) | `PENDIENTE` / `COTIZADO` / `RECHAZADO` |
| `id_presupuesto` | INTEGER NULL UNIQUE | FK `presupuestos`; única: un requerimiento genera a lo más una cotización |
| `id_usuario_resolucion` | INTEGER NULL | FK `usuarios`; quién decidió |
| `fecha_resolucion` | TIMESTAMPTZ NULL | |
| `motivo_resolucion` | VARCHAR(200) NULL | código del presupuesto o motivo del rechazo |
| `creado_en` | TIMESTAMPTZ NOT NULL | default `NOW()` |

Índices: `estado`, `id_usuario_solicitante`, `id_obra`.

## 3. API

### Levantar y consultar

```
GET  /api/v1/field/requirements/?estado=PENDIENTE
POST /api/v1/field/requirements/
```

`POST` recibe:

```json
{
  "cliente": 1,
  "obra": 3,
  "titulo": "Instalar evaporador adicional",
  "descripcion": "El cliente pide ampliar la cámara con un evaporador nuevo.",
  "prioridad": "ALTA",
  "monto_estimado": "1500000.00"
}
```

`cliente` es obligatorio; `obra`, `prioridad` y `monto_estimado` son opcionales.
Si se informa `obra`, debe pertenecer al `cliente` indicado (400 si no).

Respuesta (201):

```json
{
  "id": 1,
  "cliente_id": 1,
  "cliente_nombre": "Agrocomercial San Pedro SpA",
  "obra_id": 3,
  "obra_codigo": "OB-2026-038",
  "titulo": "Instalar evaporador adicional",
  "descripcion": "...",
  "prioridad": "ALTA",
  "monto_estimado": "1500000.00",
  "estado": "PENDIENTE",
  "solicitante_nombre": "Tecnico de Terreno",
  "presupuesto_id": null,
  "presupuesto_codigo": null,
  "resuelto_por": null,
  "fecha_resolucion": null,
  "motivo_resolucion": null,
  "creado_en": "2026-12-14T04:10:00Z"
}
```

### Convertir en cotización

```
POST /api/v1/field/requirements/<id>/quote/
{ "monto_estimado_neto": "1500000.00", "margen_esperado_pct": "20.00", "observaciones": "opcional" }
```

Crea un `Presupuesto` en `BORRADOR` con el cliente del requerimiento, el monto y
margen indicados, y deja en `observaciones` el texto
`Origen: requerimiento de terreno #<id> (<titulo>). <descripcion>`.
Devuelve el requerimiento ya en `COTIZADO` con `presupuesto_id` y
`presupuesto_codigo`.

### Rechazar

```
POST /api/v1/field/requirements/<id>/reject/
{ "motivo": "El cliente ya compró el equipo por su cuenta." }
```

Cierra el requerimiento sin tocar presupuestos. El motivo es obligatorio
(mínimo 5 caracteres).

### Códigos de respuesta

| Código | Cuándo |
|---|---|
| `201` | requerimiento creado |
| `200` | cotizado o rechazado |
| `400` | validación (obra de otro cliente, motivo corto, monto negativo) |
| `403` | rol sin permiso, o técnico intentando operar sobre una obra ajena |
| `404` | requerimiento inexistente |
| `409` | el requerimiento ya fue resuelto (cotizado o rechazado) |

## 4. Permisos

| Acción | Roles |
|---|---|
| Ver | Administrador General, Finanzas, Supervisor, Técnico |
| Levantar (POST) | Administrador General, Supervisor, Técnico |
| Cotizar / Rechazar | Administrador General, Finanzas |

Visibilidad de la lista:

- **Técnico**: solo lo que él levantó.
- **Supervisor**: lo que levantó él y lo de las obras que supervisa.
- **Administrador / Finanzas**: todo.

Un técnico no puede levantar un requerimiento sobre una obra que no tenga
asignada (`tecnico_responsable`).

## 5. Trazabilidad

Cada transición escribe en `bitacora_auditoria`:

| Acción | Cuándo |
|---|---|
| `CREAR_REQUERIMIENTO_TERRENO` | al levantar |
| `COTIZAR_REQUERIMIENTO_TERRENO` | al convertir, con `id_presupuesto` y código |
| `RECHAZAR_REQUERIMIENTO_TERRENO` | al rechazar, con el motivo |

La creación del presupuesto además deja `CREAR_PRESUPUESTO`, que ya existía.

## 6. Despliegue

**Orden obligatorio:** aplicar `database/09_requerimientos_terreno.sql` **antes**
de desplegar el código.

Si se despliega primero, el ORM pide una tabla inexistente y
`/api/v1/field/requirements/` responde 500.

```bash
psql "<External Database URL>" -f database/09_requerimientos_terreno.sql
```

El script es idempotente (`CREATE TABLE IF NOT EXISTS` + `CREATE INDEX IF NOT EXISTS`).

## 7. Pruebas

`backend/app_terreno/test_requerimientos.py` — 8 casos:

1. El técnico levanta sobre su obra (201, PENDIENTE, auditoría).
2. No puede levantar sobre una obra ajena (403).
3. La obra debe pertenecer al cliente (400).
4. Finanzas lo convierte en cotización (BORRADOR, mismo cliente, monto y emisor;
   vínculo y auditoría).
5. El técnico no puede cotizar (403).
6. No se cotiza dos veces (409).
7. El rechazo exige motivo y no genera cotización.
8. El técnico solo ve lo que levantó.

## 8. Lo que queda pendiente

| Pendiente | Dónde | Nota |
|---|---|---|
| Pantalla de levantamiento en la PWA | frontend | no incluida: este trabajo fue solo backend |
| Pantalla de revisión/cotización | frontend | Administración y Finanzas |
| Adjuntar evidencia al requerimiento | backend | hoy la evidencia vive en la hoja de servicio |
| Líneas de detalle en el presupuesto | backend + BD | el presupuesto es cabecera con monto directo |
| Generar obra al aprobar el presupuesto | backend | decisión de negocio, hoy no ocurre |
