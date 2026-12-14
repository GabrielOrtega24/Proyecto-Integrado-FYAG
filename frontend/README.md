# FYAG M05 | Maestros y administración de usuarios

Frontend basado en el paquete FYAG M05. Se conservan la portada pública, el acceso centrado, la cabecera y los temas aprobados.

## Probar la propuesta

Abre FYAG-M05.html en Chrome o Edge. En Iniciar sesión usa el selector de perfiles de demostración. Para un recorrido completo, elige Administrador General. Desde Directorio puedes gestionar clientes, proveedores y contactos. Desde Bodega entra a Mantención de catálogo. Usuarios contiene la consulta de roles y permisos.

El HTML persiste únicamente los registros de M05 en el almacenamiento local de ese navegador. Usa información ficticia. La demostración valida la contraseña temporal como parte del formulario y la descarta. Los datos simulados de los otros módulos, incluido el stock operativo de la V2, mantienen su propio estado.

## Contratos revisados

Se verificó develop en GitHub en el commit 7b7ea03. La copia local origin/develop seguía en 050498d. La revisión de rutas, permisos, serializadores y reglas de escritura se contrastó con los archivos publicados.

| Área | Ruta bajo /api/v1 | Operaciones y permisos |
|---|---|---|
| Clientes y proveedores | maestros/clientes/ y maestros/proveedores/ | Listar, crear, consultar por ID y PATCH. Administración General y Finanzas. |
| Contactos | maestros/contactos/ | Administración General y Finanzas. Un contacto pertenece a un cliente o proveedor. La relación es permanente y solo puede haber un principal activo por entidad. |
| Artículos y categorías | inventory/items/ e inventory/categories/ | Lectura para Administración General, Bodega, Finanzas y Supervisión. Escritura para Administración General y Bodega. El campo stock es de solo lectura. |
| Usuarios | auth/usuarios/ | Administración General. RUT se envía en alta. Estado y rol son editables con las restricciones del servidor. |
| Roles | auth/roles/ | Consulta de descripción y permisos para Administración General. |
| Sesión | auth/login/ y auth/me/ | La conexión de prueba usa una cuenta Django del mismo rol que el perfil seleccionado. |

Las rutas de lista del catálogo devuelven activos. La vista conectada incluye consulta por ID para recuperar fichas inactivas y reactivarlas, sin ampliar el contrato. El servidor declara el campo de imagen, pero su validación rechaza cargas. Por eso el mantenimiento excluye archivos de imagen.

## Archivos

| Archivo | Cambio |
|---|---|
| src/features/maestros/Masters.jsx | Listados, búsqueda, filtros, ficha, formularios, confirmación de estado, roles y conexión local. Reutiliza Head, Tabs, Panel, Data, Detail y Dialog. |
| src/features/maestros/contracts.mjs | Rutas, campos, permisos de presentación, validación y datos ficticios. Reutiliza el validador de RUT. |
| src/features/maestros/service.mjs | Persistencia en navegador y adaptador de lectura, POST y PATCH para Django. |
| src/features/maestros/masters.css | Estilos propios con los tokens de Fase I. |
| src/main.jsx, src/features/Lists.jsx, src/features/Actions.jsx y src/ui/Shell.jsx | Vinculan Directorio, Usuarios y Mantención de catálogo desde la navegación aprobada. |
| vite.config.js y empaquetar.mjs | Proxy opcional para Django local y salida portátil de revisión. |
| tests/m05.cjs y tests/m05-contract.test.mjs | Recorridos de navegador y comprobaciones de permisos y contrato. |

## Estado de las pruebas

- Chrome con datos ficticios. Alta de clientes, proveedores, contactos, artículos, categorías y usuarios. Consulta de roles, edición de cliente, recarga, inactivación y reactivación de cliente y artículo. El stock inicial del artículo quedó en cero.
- Perfil Consulta. Sin acceso a los maestros ni acciones de edición. Se comprobó también el rechazo en la capa de servicio. Finanzas pudo consultar catálogo sin editarlo.
- Validación. El RUT inválido mostró el error y mantuvo la razón social capturada.
- Contrato en pruebas de Node. El adaptador envía PATCH al recurso por ID y vuelve a consultar la ficha. El payload de edición de artículo excluye stock. Estas pruebas simulan la respuesta HTTP.
- Pendiente. Validar en Django con una base aislada. El entorno no tenía Django o DRF y la descarga de dependencias falló por DNS. No se verificaron los JWT, las migraciones ni la escritura real en base de datos.

## Ejecutar con Django local

Se usa una instalación de prueba de Django con los registros ficticios del equipo. El adaptador reutiliza los endpoints existentes. El token de acceso se conserva en memoria mientras está abierta la sección. Si expira o se cambia de sección, se puede conectar de nuevo. El HTML portátil trabaja en modo de demostración.

Con Node y las dependencias del paquete instaladas, iniciar Vite desde la copia mediante PowerShell.

```powershell
$env:FYAG_M05_DJANGO='http://127.0.0.1:8000'
npm run dev -- --mode offline
```

Abre el servidor de Vite, elige un perfil de demostración y entra al recurso. Usa Conectar Django y las credenciales ficticias del entorno. Para la prueba portátil compila con npm run build:offline y npm run portable. La compilación de Tailwind queda fuera de la comprobación de este entorno.
## Ejecutar el frontend conectado

Inicia Django con la base local de pruebas y verifica que /api/v1/health/ responda con database_connected: true. Después arranca el frontend en su carpeta.

    npm run dev

El proxy utiliza http://127.0.0.1:8000 por defecto. El inicio de sesión principal autentica contra Django y Maestros comparte esa misma sesión. El frontend compilado debe servirse junto a /api/v1 o configurarse antes de compilar con VITE_API_BASE_URL.

FYAG-M05.html conserva la demostración portátil original (congelada). El build actual es npm run build y siempre monta la app conectada a Django; el modo demo que generaba la app vieja con datos inventados quedó bloqueado.

El backend actual carece de una ruta para registrar y cotizar requerimientos levantados en terreno. Las compras usan las operaciones de creación y confirmación disponibles. La API de documentos de compra carece de una ruta para editar borradores existentes.

## Selector para la presentación local

En la base de prueba con las cuentas del seed, inicia Django con DEBUG y la
variable FYAG_PRESENTATION_ENABLED=1. En PowerShell, define ambas variables
antes de arrancar Django o el script de arranque local:

```powershell
$env:DEBUG='true'
$env:FYAG_PRESENTATION_ENABLED='1'
```

En el frontend conectado, inicia sesión una vez como Administración General.
Abre el menú de la cuenta, elige **Cambiar perfil** y selecciona una cuenta
de prueba. Cada perfil conserva sus permisos reales. Para terminar, usa
**Volver a Administración General** o cierra sesión. La recarga vuelve a
la sesión principal. El selector solo se habilita en un entorno de prueba
con la configuración anterior.
