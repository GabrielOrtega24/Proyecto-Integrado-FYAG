# Frontend web y PWA — FYAG

Aplicación SPA en **React 18.3 + Vite 8.4** para la plataforma integrada de Frío y Agroindustria SpA (FYAG). Incluye portada pública, inicio de sesión contra Django y la aplicación conectada por rol (Administrador General, Finanzas, Bodega, Supervisor, Técnico de Terreno y Perfil Consulta), con PWA de terreno para el técnico.

La guía general del proyecto (arquitectura, base de datos, instalación local, despliegue y pruebas) está en el [README principal](../README.md).

## Requisitos

- Node.js 20+ y npm.
- Backend Django levantado en `http://127.0.0.1:8000` (para desarrollo local) o la URL pública de Render.

## Ejecución local

```powershell
cd frontend
npm install
npm run dev
```

Abre `http://localhost:5173`. En desarrollo, Vite hace proxy de `/api/v1` hacia `http://127.0.0.1:8000` por defecto. Para apuntar a otra instancia local puedes definir `FYAG_M05_DJANGO` antes de iniciar:

```powershell
$env:FYAG_M05_DJANGO = "http://127.0.0.1:8000"
npm run dev
```

## Build de producción

```powershell
$env:VITE_API_BASE_URL = "https://proyecto-integrado-fyag.onrender.com/api/v1"
npm run build
```

El build queda en `dist/` y siempre monta la aplicación conectada a Django (la compilación del modo demo antiguo con datos ficticios está bloqueada en `vite.config.js`). En Vercel se configura `VITE_API_BASE_URL` con la URL de la API de Render y el directorio de salida `dist`. Si frontend y API comparten dominio, usa `VITE_API_BASE_URL=/api/v1` con el rewrite correspondiente hacia Render.

- Aplicación publicada: https://proyecto-integrado-fyag.vercel.app
- API publicada: https://proyecto-integrado-fyag.onrender.com/api/v1/

## Cuentas de demostración

Contraseña para todas: `Fyag2026!`.

| Rol | RUT | Vista inicial |
| :--- | :--- | :--- |
| Administrador General | `11111111-1` | Resumen operativo |
| Administrativo y Finanzas | `12345678-5` | Finanzas |
| Administrador de Bodega | `13456789-9` | Inventario (Bodega) |
| Supervisor de Obras | `14567890-0` | Obras |
| Técnico de Terreno (PWA) | `15678901-1` | Trabajo en terreno |
| Perfil Consulta | `16789012-1` | Bitácora (Auditoría) |

El botón «Seleccionar perfiles (Modo demostración)» del login abre una maqueta histórica con datos ficticios en memoria; no es la aplicación conectada ni debe usarse para evaluar el sistema.

## Autenticación y sesión

- El login envía RUT y contraseña a `POST /api/v1/auth/login/`; la sesión usa JWT (`access` + `refresh`) guardado en `sessionStorage`, por lo que cada pestaña mantiene su propia sesión.
- Al cerrar sesión se limpian los tokens de la pestaña.
- En producción, `DEBUG=False` oculta el selector de cambio de perfil para presentaciones.

## Estructura principal

```text
src/
  main.jsx               Entrada React; monta la app conectada (LiveApp)
  live/                  Aplicación conectada a Django
    LiveApp.jsx          Shell, navegación por rol y carga de datos
    FieldPage.tsx        PWA del Técnico de Terreno (checklist, firma, cola offline)
    LiveSections.jsx     Presupuestos, Finanzas, Cuadraturas, Reportes, Hojas,
                         Bitácora, Discrepancias y Requerimientos
    PurchasesPage.tsx    Compras: borradores, confirmación y notas de crédito
    CardexOperations.tsx Kardex: despachos, movimientos especiales y reversas
    WorkDetail.tsx       Ficha de obra, hojas, despachos, edición y estados
    components.css       Estilos de los componentes conectados
    services/            API REST, autenticación y almacenamiento offline (IndexedDB)
    types.ts             Tipos de la API y del dominio
  features/              Portada pública, login, maestros y componentes base
  ui/                    Componentes, tokens de diseño y estilos globales
```

La PWA del Técnico se apoya en `IndexedDB` (`src/live/services/offlineReports.ts`) para guardar partes pendientes, borradores y la cola de sincronización. No hay Service Worker: sin conexión funciona con la pestaña ya abierta y sincroniza al volver la red; recargar o abrir la app desde cero sin conexión falla.

## Pruebas

```powershell
cd frontend
npm test
npm run build
```

Referencia de la entrega: **20 tests OK** y build correcto.

Los archivos `FYAG-M05.html`, `empaquetar.mjs`, `npm run build:offline`, `npm run portable` y `npm run test:browser` corresponden a la maqueta histórica M05 y no forman parte del flujo conectado de entrega.
