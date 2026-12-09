# FYAG | Gestión operacional

Frontend web y PWA de Terreno para Frío y Agroindustria SpA. Usa el mismo backend Django del repositorio.

## Desarrollo local

Prepara PostgreSQL y ejecuta las migraciones del backend según el [README principal](../README.md). Levanta Django en `127.0.0.1:8000`. En otra terminal, desde `frontend`, ejecuta:

```sh
npm ci
npm run dev
```

Vite redirige las solicitudes `/api/v1` al backend local. Si Django corre en otra dirección, copia `.env.example` a `.env.local` y ajusta `FYAG_BACKEND_URL`. La opción `VITE_DEMO_MODE=true` habilita una sesión de demostración aislada.

## Pruebas y despliegue

```sh
npm run build
npm run preview
```

Usa la vista previa para probar el service worker de la PWA. En un despliegue por separado, configura `VITE_API_BASE_URL` con la URL de Django terminada en `/api/v1` antes de compilar, y agrega el origen del frontend a `CORS_ALLOWED_ORIGINS` en Django. Sirve ambos por HTTPS. El contenido compilado queda en `dist/`.

## Flujos conectados

- **Autenticación.** Inicio de sesión por RUT y contraseña, perfil, renovación de JWT y cierre de sesión. El menú respeta los permisos de los endpoints de Django.
- **Compras.** Registra y confirma facturas, boletas y guías. Administración y Finanzas pueden conciliar guías y crear notas de crédito sobre líneas devolvibles. Al confirmar se recargan Inventario y Cardex.
- **Bodega y Obras.** Catálogo, alta de obras, historial y cambios de estado, despachos, movimientos especiales y solicitudes de reversa con aprobación o rechazo.
- **Reportes.** Descarga desde Django en Excel o PDF los informes operativos, financieros, de mermas, cuadraturas y rentabilidad estimada por obra.
- **Terreno.** El técnico consulta sus obras y un catálogo sin precios. Los partes se guardan en IndexedDB por cuenta, con checklist, consumos, fotos WebP y firma PNG. Al volver la conexión se envía primero la hoja por `/field/sheets/sync/` con su UUID y luego se adjuntan los archivos con `multipart/form-data`. El backend informa las discrepancias de stock y verifica la firma al emitir el PDF.

La PWA requiere una sesión iniciada y una carga del catálogo y obras con conexión antes de trabajar sin red. Los partes de instalaciones anteriores que se guardaron sin identificar una cuenta se conservan en el dispositivo para recuperación y requieren revisión antes de enviarse. Los avances guardados y las entregas firmadas se registran como partes separados.
