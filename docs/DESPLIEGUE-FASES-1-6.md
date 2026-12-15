# Despliegue de las fases 1 a 6 — coherencia frontend/backend

Rama: `feature/coherencia-datos-ficha-obra`
Base: `develop` (`05f0941`)
Última actualización: 12-12-2026

Checklist para llevar a producción los cambios de las fases 1 a 6 sin romper el sistema.
Cubre qué quedó commiteado, en qué orden desplegar, qué configurar en Vercel, qué se quitó del
frontend y qué verificaciones hacer después.

---

## 1. Estado del repositorio

| Ubicación | Commit | Contenido |
| --- | --- | --- |
| `origin/feature/coherencia-datos-ficha-obra` | `313cf2b` | Fase 1 (verdad de datos) + Fase 2 (ficha de obra) |
| `origin/feature/coherencia-datos-ficha-obra` | `5422a51` | Backend: fechas planificadas de obra |
| `origin/develop` | `05f0941` | Base, sin tocar |
| Trabajo local | — | **Fases 3, 4, 5 y 6 sin commitear** |

> **Lo primero:** las fases 3 a 6 solo existen en el equipo local. Si se mergea hoy, se
> despliega hasta la Fase 2.

Antes de mergear hay que resolver:

- **Commitear las fases 3 a 6.** La Fase 3 incluye un cambio de backend
  (`backend/app_auditoria/views.py`: filtro `id_registro_afectado`) y su test
  (`backend/app_auditoria/test_bitacora.py`).
- **`.gitignore`**: tiene un cambio previo a este trabajo (agrega `.atl/`). Decidir si entra.
- **`docs/GUIA_BACKEND.md`**: sin trackear, ajeno a este trabajo. Si se commitea, actualizar la
  línea que indica cargar `database/01..06`; ahora es `01..07` (el `README.md` ya lo refleja).

No hay migraciones nuevas de Django: los modelos de dominio son `managed = settings.TESTING`,
así que `makemigrations` no genera nada para estas tablas.

---

## 2. Orden de despliegue

```bash
# 1. Esquema y parches (antes que cualquier código)
psql "<External Database URL de Render>" -f database/07_fechas_obra.sql
psql "<External Database URL de Render>" -f database/08_discrepancias_rn19.sql
psql "<External Database URL de Render>" -f database/09_requerimientos_terreno.sql
psql "<External Database URL de Render>" -f database/10_horas_hojas.sql

# 2. Código: commit + push de las fases 3-6, merge a develop
#    Render despliega desde develop (render.yaml: branch: develop)

# 3. Frontend: rebuild en Vercel
```

### Parches 08..10 (todos idempotentes)

| Script | Qué agrega | Si falta |
| --- | --- | --- |
| `08_discrepancias_rn19.sql` | Columnas de resolución en `consumos_material` | `/field/discrepancies/` responde 500 |
| `09_requerimientos_terreno.sql` | Tabla `requerimientos_terreno` | `/field/requirements/` responde 500 |
| `10_horas_hojas.sql` | Hojas que respaldan `obras.horas_hombre_totales` y sincroniza la columna | La ficha muestra horas sin hojas que las respalden |

### Por qué el SQL va primero

`render.yaml` ejecuta solo `python manage.py migrate` en el build, y para este cambio eso es un
no-op. El esquema lo define el SQL (`database/01_schema_ddl.sql` + parches `04..07`).

Si el código nuevo llega a Render sin las columnas, el ORM solicita `obras.fecha_inicio` y
**falla toda consulta a `Obra`**: `/works/`, el dashboard y la PWA de terreno quedan fuera de
servicio.

`database/07_fechas_obra.sql` es idempotente y retrocompatible: puede aplicarse hoy mismo, sin
desplegar nada, y el código actual lo ignora.

### Si el orden se invierte

Desplegar el frontend antes que el backend **no** rompe nada: la ficha muestra "—" en las fechas
y la bitácora filtra en cliente. El único orden peligroso es backend sin SQL.

---

## 3. Configuración del frontend (Vercel)

`frontend/vercel.json` compila con `npm run build`, publica `dist` y no tiene proxy de API. En
producción, el navegador apunta a `/api/v1` de **su propio dominio** salvo que se configure algo.
Hay dos caminos válidos; elegir uno.

### Opción A — Variable de entorno + CORS

1. En Vercel: `VITE_API_BASE_URL=https://proyecto-integrado-fyag.onrender.com/api/v1`
2. En Render: agregar el dominio de Vercel a `CORS_ALLOWED_ORIGINS`
   (por defecto solo permite `http://localhost:5173,http://127.0.0.1:5173`).

### Opción B — Rewrite en Vercel (recomendada)

Sin CORS y sin variable. En `frontend/vercel.json`, antes del catch-all de la SPA:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "framework": "vite",
  "buildCommand": "npm run build",
  "outputDirectory": "dist",
  "rewrites": [
    {
      "source": "/api/v1/(.*)",
      "destination": "https://proyecto-integrado-fyag.onrender.com/api/v1/$1"
    },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

### Nunca en producción: accesos rápidos de QA

La pantalla de login tiene un panel con un botón por perfil de prueba. Se activa **solo** con:

```
VITE_QA_QUICK_LOGIN=true
VITE_QA_PASSWORD=<contraseña de las cuentas del seed>
```

`VITE_QA_QUICK_LOGIN` **no debe existir en Vercel**. Si se configura, el panel queda visible para
cualquiera que abra el login. Con la variable ausente, el build de producción no incluye el panel,
ni la contraseña, ni los RUT del seed (verificado compilando y revisando `dist/assets/*.js`).

Para desarrollo local, crear `frontend/.env.development.local` (solo lo carga el modo desarrollo,
así `npm run build` nunca lo ve):

```
VITE_QA_QUICK_LOGIN=true
VITE_QA_PASSWORD=<contraseña del seed>
```

---

## 4. Qué se quitó, qué se quedó, qué se agregó

### Se quitó (frontend)

- El campo `progress` de `Work`, `FieldWork` y del dashboard.
- La columna "AVANCE %" y todas las barras de progreso: Obras, Reportes, dashboard y PWA de terreno.
- Los estados inexistentes `En ejecución`, `Planificada` y `En revisión`.
- El panel de estado suelto con botón "Historial" (ahora embebido en la ficha de obra).
- Los porcentajes y estados falsos de los datos de demostración.
- Helpers duplicados en `App.tsx` (`money`, `moneyOrDash`, `statusClass`), movidos a `utils/`.

### Se quedó intacto

- Los cuatro estados oficiales de `Obra.ESTADOS_OBRA` y la máquina de estados RN-07 a RN-10.
- Compras, notas de crédito, kardex, inventario, reportes, hojas de servicio, evidencias y
  autenticación: **sin cambios**.
- El RBAC: no se relajó ningún permiso.
- El modo demostración (sigue disponible, ahora con datos coherentes).

### Se agregó

**Frontend**

| Fase | Entrega |
| --- | --- |
| 1 | Estados reales, consumo de presupuesto con semáforo RN-14, montos ocultos como "—" |
| 2 | Ficha de obra (`GET /works/<id>/`): responsables, costos, margen, checklist RN-07, estado e historial |
| 3 | Trazabilidad: materiales despachados, hojas de servicio con checklist/consumos/evidencias, bitácora |
| 4 | Edición y reasignación de responsables, con los límites de cada rol |
| 5 | Perfil del usuario y actividad del técnico (`/auth/me/`, `/field/my-works/`, `/field/sheets/`) |
| 6 | Accesos rápidos de QA en el login, detrás de flag |

**Backend (solo dos cambios, ambos aditivos)**

- `Obra.fecha_inicio` y `Obra.fecha_estimada_termino` (`DateField`, nullable), expuestas como
  `startDate` y `estimatedEndDate` en `GET /works/<id>/` y editables por `PATCH /works/<id>/`.
  Incluye validación `inicio <= término` y su registro en auditoría.
- Filtro `id_registro_afectado` en `GET /auditoria/bitacora/`.

---

## 5. Verificación después del deploy

Antes de tocar el remoto:

- `cd frontend && npm run build` → verde.
- `cd backend && python -m pytest` → 213 passed, 27 skipped.
- `python manage.py check` → sin issues.

Prueba de humo por rol (contraseña de las cuentas de prueba del seed):

| Rol | RUT | Qué probar |
| --- | --- | --- |
| Admin General | `11111111-1` | Ficha de OB-2026-038: despachos, hoja con checklist y evidencias, bitácora, editar obra |
| Administrativo y Finanzas | `12345678-5` | Editar presupuesto; **no** debe ver hojas de servicio ni bitácora |
| Admin de Bodega | `13456789-9` | Montos como "—"; sin botón de edición, sin hojas, sin bitácora |
| Supervisor de Obras | `14567890-0` | Solo sus obras; edita técnico; **no** ve bitácora |
| Técnico de Terreno | `15678901-1` | PWA de terreno y "Mi perfil" con sus obras y hojas |
| Perfil Consulta | `16789012-1` | Solo lectura, con bitácora visible |

---

## 6. Pendientes conocidos

- **Las fechas aparecen como "—" después del deploy.** Las columnas nacen en `NULL`. Para
  poblarlas: admin de Django (`ObraAdmin` ya las permite), `PATCH /works/<id>/`, o el bloque
  opcional comentado al final de `database/07_fechas_obra.sql` (trae las tres obras demo).
- **La bitácora de OB-2026-038 tiene cuatro entradas `ACTUALIZAR_OBRA`** generadas durante la
  verificación de la Fase 4 (técnico y horas, ida y vuelta). El registro es inmutable; los datos
  quedaron en su valor original.
- **No existe porcentaje de avance de obra.** El backend no lo almacena; se usa consumo de
  presupuesto como indicador real. Un avance propiamente dicho requiere un campo nuevo.
- **El perfil del técnico no muestra datos personales** (teléfono, dirección, especialidades):
  el modelo `Usuario` no los tiene.
- **La nota de "obra cerrada" de la Fase 4** no se pudo ejercitar: no hay obras cerradas en la
  base de demostración.
- **PWA:** tras desplegar, una app instalada puede mostrar la versión anterior hasta la siguiente
  apertura (el service worker usa `autoUpdate`).
- La rama todavía no tiene Pull Request.
