# Proyecto [Omega] — Plataforma Integrada LOMT (FYAG)

Sistema ERP Web + Aplicación Móvil PWA para **Frío y Agroindustria SpA (FYAG)** (Chillán, Región de Ñuble), desarrollado para la asignatura *Proyecto Integrado (TIHV43)* — **Grupo D**: Gabriel Ortega, Diego Márquez, Esteban Muñoz y Vicente Cacerez.

La solución integra la gestión comercial, de obras, bodega, compras, finanzas y terreno en una sola plataforma con control de acceso por roles (RBAC). El backend expone una API REST sobre Django/PostgreSQL y el frontend entrega una SPA responsive con modo PWA para el Técnico de Terreno, incluyendo cola de envíos offline en el dispositivo.

## Enlaces de la solución

- **Aplicación web/PWA:** https://proyecto-integrado-fyag.vercel.app
- **API REST:** https://proyecto-integrado-fyag.onrender.com/api/v1/
- **Health check API:** https://proyecto-integrado-fyag.onrender.com/api/v1/health/
- **Repositorio:** https://github.com/GabrielOrtega24/Proyecto-Integrado-FYAG

> La raíz `/` del servicio de Render responde `404` porque solo hospeda la API (`/api/v1/...`). La aplicación se abre en la URL de Vercel.

## Arquitectura

- **Backend:** Python 3.12 + Django 5.1.3 + Django REST Framework 3.15 + SimpleJWT + Argon2id + psycopg 3 + ReportLab + openpyxl. Servido con Gunicorn y WhiteNoise en **Render** (`render.yaml`, `rootDir: backend`).
- **Base de datos:** PostgreSQL 16 en **Neon**. Esquema relacional en 3FN con **28 tablas de dominio + 1 vista** (`vw_ultimos_3_precios_articulos`), además de las tablas internas de Django. Incluye columnas `JSONB` con índices `GIN`, índices de apoyo, restricciones `CHECK`, claves foráneas y triggers de integridad (bloqueo de borrado físico RN-01 y reversión automática de notas de crédito RN-13).
- **Frontend:** React 18.3 + Vite 8.4, tokens de diseño con temas claro/oscuro, vistas por rol y PWA de terreno. El build de producción se despliega en **Vercel**.
- **Almacenamiento:** `default_storage` de Django para evidencias. En producción/desarrollo se puede usar un volumen persistente (`EVIDENCIAS_MEDIA_ROOT`) o un bucket S3-compatible privado (`EVIDENCIAS_S3_BUCKET`, `EVIDENCIAS_S3_ENDPOINT`, `AWS_REGION`, credenciales AWS). La firma de ejemplo de la hoja 1 del seed está empaquetada en `backend/app_terreno/seed_assets/firma_cliente.png` para que el comprobante PDF funcione sin depender de archivos externos.
- **Offline PWA:** cola de partes en `IndexedDB` + caché de obras/catálogo en `sessionStorage`. El envío se sincroniza al recuperar la conexión.

## Módulos funcionales

- **Resumen y Alertas:** indicadores operativos (obras en proceso, cobros, pagos, stock crítico) y alertas de artículos con stock disponible ≤ mínimo.
- **Obras:** ficha completa (cliente, ubicación, responsables, horas-hombre, presupuesto, costos, márgenes, semáforo), reglas de cierre RN-07, edición controlada, estados e historial, materiales despachados, hojas de servicio y bitácora.
- **Hojas de servicio:** consulta de hojas de terreno, checklists, consumos, evidencias y descarga de comprobante PDF (CU-12) para hojas firmadas.
- **Bodega / Inventario:** existencias físicas, comprometidas y disponibles, estados Normal/Bajo/Crítico, reservas de stock y Mantención de catálogo (artículos y categorías).
- **Kardex:** movimientos valorizados a PMP, despacho a obras, movimientos especiales (merma, devolución a proveedor, uso interno, ajuste con signo), solicitud de reversa y aprobación/rechazo por Administrador.
- **Cuadraturas:** apertura de conteos físicos, registro de conteo por artículo, cierre y aprobación de ajustes por Administrador.
- **Discrepancias de stock (RN-19):** consumos de terreno sin stock suficiente que Bodega puede rechazar o regularizar contra inventario.
- **Compras:** borradores y confirmación de facturas, boletas y guías de despacho con actualización de stock, PMP, Kardex y cuentas por pagar; notas de crédito con reversión automática de inventario.
- **Comercial (Requerimientos):** levantamiento de requerimientos en terreno, cotización que genera un presupuesto en borrador o rechazo con motivo.
- **Presupuestos:** creación, edición, emisión y resolución (aprobar/rechazar) exclusiva del Administrador General.
- **Finanzas:** cuentas por pagar y por cobrar, registro de pagos/cobros con validación de saldo e idempotencia.
- **Directorio:** clientes, proveedores y contactos.
- **Reportes:** exportación a Excel/PDF de reportes operativo, financiero, mermas, cuadraturas y rentabilidad.
- **Auditoría:** bitácora inmutable de acciones sobre el sistema.
- **Usuarios:** mantención de usuarios y roles RBAC con protecciones de auto-edición.
- **PWA Técnico de Terreno:** checklist por botones, horas, fotos, consumo de materiales, incidencia, firma de cliente (Ley 19.799), partes parciales, borradores, cola offline y sincronización.

## Credenciales de demostración

Todas las cuentas seed usan la contraseña **`Fyag2026!`**. Son cuentas de demostración; cámbialas antes de un uso real.

| Rol RBAC | RUT | Vista inicial |
| :--- | :--- | :--- |
| Administrador General | `11111111-1` | Resumen operativo |
| Administrativo y Finanzas | `12345678-5` | Finanzas |
| Administrador de Bodega | `13456789-9` | Inventario (Bodega) |
| Supervisor de Obras | `14567890-0` | Obras |
| Técnico de Terreno (PWA) | `15678901-1` | Trabajo en terreno |
| Perfil Consulta (solo lectura) | `16789012-1` | Bitácora (Auditoría) |

> El botón «Seleccionar perfiles (Modo demostración)» del login corresponde a una maqueta antigua con datos ficticios en memoria. La aplicación real es la que se inicia con RUT + contraseña contra Django; no uses el modo demostración para evaluar el sistema.

## Estructura del repositorio

```text
backend/                 API REST Django (apps por dominio, tests, seed assets)
frontend/                SPA React + Vite + PWA (src/live contiene la app conectada)
database/                DDL, seed y parches SQL (01, 02, 03 y 04..11)
qa/                      Colección Postman de la API
docs/                    Documentación técnica de apoyo
render.yaml              Configuración de despliegue en Render
```

Scripts SQL:
- `01_schema_ddl.sql`: esquema completo (tablas, índices, triggers, vista).
- `02_seed_data.sql`: datos de ejemplo y credenciales demo.
- `03_queries_optimizacion.sql`: consultas de validación/optimización para evidencia QA (no crea esquema).
- `04..11`: parches idempotentes (historial de compras, notas de crédito, conciliación de guías, fechas de obra, discrepancias RN-19, requerimientos de terreno, horas respaldadas por hojas y firma seed verificable).

## Instalación local (Windows)

### Requisitos
- PostgreSQL 16 con `psql` en el `PATH` (por ejemplo `C:\Program Files\PostgreSQL\16\bin`).
- Python 3.12.
- Node.js 20+ y npm (Vite 8).
- Repositorio clonado y ubicado en una carpeta local.

### Base de datos

Crear rol y base (desde `psql` como superusuario):

```sql
CREATE ROLE fyag_local LOGIN;
\password fyag_local
CREATE DATABASE fyag_local OWNER fyag_local ENCODING 'UTF8' TEMPLATE template0;
\q
```

Cargar esquema, seed y parches `04` a `11` (en CMD desde la raíz):

```bat
set "PGCLIENTENCODING=UTF8"
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U fyag_local -d fyag_local -W -f database/01_schema_ddl.sql -f database/02_seed_data.sql -f database/04_actualizar_historial_compras.sql -f database/05_notas_credito.sql -f database/06_conciliar_guias.sql -f database/07_fechas_obra.sql -f database/08_discrepancias_rn19.sql -f database/09_requerimientos_terreno.sql -f database/10_horas_hojas.sql -f database/11_firma_seed_verificable.sql
```

Los parches `08` a `11` son idempotentes. El parche `11` normaliza la firma sintética de la hoja 1 del seed; el backend también reconoce la fila original, por lo que es opcional para que el comprobante PDF se genere. En una base ya cargada, ejecuta solo los parches pendientes (`04..11`) según corresponda.

### Backend

```bat
py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r backend\requirements.txt
cd backend
if not exist .env copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
notepad .env
```

Completar `backend/.env`:

```dotenv
DJANGO_SECRET_KEY=CLAVE_GENERADA
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgresql://fyag_local:CONTRASENA_LOCAL@127.0.0.1:5432/fyag_local?sslmode=disable
```

Variables opcionales: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`; `EVIDENCIAS_MEDIA_ROOT` o `EVIDENCIAS_S3_BUCKET`/`EVIDENCIAS_S3_ENDPOINT`/`AWS_REGION` para evidencias persistentes.

Verificar conexión, migrar y ejecutar:

```bat
python manage.py shell -c "from django.db import connection; print(connection.vendor, connection.settings_dict['HOST'], connection.settings_dict['NAME'])"
python manage.py migrate --noinput
python manage.py check
python manage.py runserver 127.0.0.1:8000
```

Comprobar `http://127.0.0.1:8000/api/v1/health/` (`database_connected: true`). La cuenta de ejemplo del seed se puede cambiar con `python manage.py changepassword 11111111-1`.

### Frontend

En otra terminal:

```powershell
cd frontend
npm install
npm run dev
```

Abre `http://localhost:5173`. En desarrollo Vite hace proxy de `/api/v1` a `http://127.0.0.1:8000` (se puede cambiar con la variable `FYAG_M05_DJANGO`). Para apuntar a otra API en un build:

```powershell
$env:VITE_API_BASE_URL = "https://proyecto-integrado-fyag.onrender.com/api/v1"
npm run build
```

El resultado queda en `frontend/dist` y siempre monta la aplicación conectada a Django (el build del modo demo antiguo está bloqueado).

## Pruebas y QA

Backend (Django):

```powershell
cd backend
python manage.py test
```

Referencia de la entrega: **275 tests OK (27 skipped)**. Las pruebas de Compras con PostgreSQL requieren una base desechable `fyag_qa` y las variables `DATABASE_URL`/`FYAG_TEST_DATABASE_URL` apuntando a ella; el detalle está en `docs/` y en los propios tests.

Frontend:

```powershell
cd frontend
npm test
npm run build
```

Referencia: **20 tests OK** y build Vite correcto.

QA manual/API:
- Colección Postman: `qa/FYAG_Omega_Postman_Collection.json`.
- Pruebas funcionales de los 6 perfiles (UI + API), PWA en móvil y flujo offline con sincronización.
- Consultas de evidencia y optimización: `database/03_queries_optimizacion.sql`.

## Despliegue

### Base de datos (Neon PostgreSQL 16)
Ejecutar los scripts `01,02,04..11` sobre una base nueva; si la base ya existe, aplicar los parches pendientes (`04..11`) desde SQL Editor o `psql` con la cadena de conexión de Neon (`sslmode=require`).

### Backend (Render)
- Rama: `develop`. El archivo `render.yaml` define el servicio con `rootDir: backend`.
- Build: `pip install -r requirements.txt && python manage.py migrate --noinput && python manage.py collectstatic --noinput`.
- Start: `gunicorn config.wsgi:application`.
- Health check: `/api/v1/health/`.
- Variables mínimas: `DATABASE_URL`, `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=.onrender.com` (y opcionalmente `EMAIL_*`, `EVIDENCIAS_*`).
- Flujo con repositorio espejo/fork: sincronizar la rama `develop` y ejecutar **Manual Deploy** en Render cuando se publique un cambio de código. El plan gratuito puede dormir; la primera solicitud tarda unos segundos.

### Frontend (Vercel)
- Directorio `frontend`, build `npm run build`, salida `dist`.
- Variable de entorno: `VITE_API_BASE_URL=https://proyecto-integrado-fyag.onrender.com/api/v1`.
- Si se usa el mismo dominio para frontend y API, configurar el rewrite de `/api/v1` hacia Render y dejar `VITE_API_BASE_URL=/api/v1`.
- Desplegar después de actualizar `develop` y verificar con recarga forzada (`Ctrl+F5`).

### Almacenamiento de evidencias y correo
- Para conservar fotos y firmas entre despliegues, asignar un volumen persistente (`EVIDENCIAS_MEDIA_ROOT`) o configurar un bucket S3-compatible privado (`EVIDENCIAS_S3_BUCKET`, `EVIDENCIAS_S3_ENDPOINT`, credenciales). Al cambiar de almacenamiento, copiar las evidencias conservando sus claves y verificar la descarga del comprobante.
- El correo es opcional y best-effort: configurar `EMAIL_*` y `DEFAULT_FROM_EMAIL`. El resumen programado de Finanzas se ejecuta con `python manage.py enviar_alertas_dashboard --dias 7` desde `backend` con las variables del servicio.

## Limitaciones conocidas

- La PWA guarda partes y avances sin conexión en `IndexedDB`, pero **no** incluye Service Worker: recargar o abrir la app desde cero sin red falla (`ERR_INTERNET_DISCONNECTED`). El flujo offline funciona con la pestaña ya abierta y sincroniza al volver la red.
- Un presupuesto aprobado no crea obras ni movimientos automáticamente; una obra puede vincularse a un presupuesto aprobado (`obras.id_presupuesto`) y las Cuentas por Cobrar consideran obras `FINALIZADA` con presupuesto aprobado vinculado.
- El botón de modo demostración del login es una maqueta heredada con datos ficticios; no forma parte de la aplicación conectada.
- Los borrados físicos están bloqueados por diseño (RN-01); los registros se inactivan o compensan con movimientos/notas de crédito.
