# Proyecto [Omega] — Plataforma Integrada LOMT (FYAG)

Sistema ERP Web + Aplicación Móvil PWA para **Frío y Agroindustria SpA (FYAG)** (Chillán, Región de Ñuble), desarrollado en el marco de la asignatura *Proyecto Integrado (TIHV43)* — Grupo D (Gabriel Ortega, Diego Márquez, Esteban Muñoz, Vicente Cacerez).

## Arquitectura y Despliegue Cloud
- **Backend API REST**: Python 3.12 + Django 5.1.3 + Django REST Framework + SimpleJWT + Argon2id (`Render Cloud Free`).
- **Base de Datos Relacional + Documental**: PostgreSQL 16 (24 tablas en 3FN + columnas `JSONB` con índices `GIN`, triggers antifraude RN-01 y reversión automática de Notas de Crédito RN-13) alojada en **Neon Cloud**.
- **Almacenamiento No Estructurado y Offline**: Bucket privado `fyag-evidencias` (S3-compatible) + `IndexedDB` en PWA Móvil.
- **URL API Publicada**: `https://proyecto-integrado-fyag.onrender.com/api/v1/health/`

## Almacenamiento de evidencias

- Para conservar fotos y firmas entre despliegues, asigna un volumen persistente a `EVIDENCIAS_MEDIA_ROOT` o configura un bucket privado con `EVIDENCIAS_S3_BUCKET` y sus credenciales. Para un servicio compatible con S3, indica también `EVIDENCIAS_S3_ENDPOINT`. Cuando cambies de almacenamiento, copia las evidencias conservando sus claves y verifica que las hojas existentes puedan generar su comprobante.

## Credenciales de Prueba (6 Perfiles RBAC)
Contraseña unificada para pruebas funcionales y QA: **`Fyag2026!`**

| Rol RBAC | RUT | Ruta Destino |
| :--- | :--- | :--- |
| Administrador General | `11111111-1` | `/dashboard` |
| Administrativo y Finanzas | `12345678-5` | `/finanzas` |
| Administrador de Bodega | `13456789-9` | `/bodega` |
| Supervisor de Obras | `14567890-0` | `/obras` |
| Técnico de Terreno (PWA) | `15678901-1` | `/pwa/mis-obras` |
| Perfil Consulta (Solo Lectura) | `16789012-1` | `/auditoria` |

## Alertas por correo

- Configura SMTP mediante las variables `EMAIL_*` y `DEFAULT_FROM_EMAIL`. Para el resumen programado de Finanzas, configura un programador del entorno que ejecute `python manage.py enviar_alertas_dashboard --dias 7` desde `backend` con las mismas variables del servicio web. Elige la frecuencia y hora con el equipo y valida un envío de prueba.

## Frontend web y PWA

Consulta la [guía del frontend](frontend/README.md) para conectarlo a la API local o al backend desplegado.

## Arranque local del backend en Windows

Usa una instalación local de PostgreSQL 16 con las herramientas de línea de comandos y Python 3.12. Ejecuta los bloques en CMD desde la raíz del repositorio, salvo donde se indique lo contrario.

### Base de desarrollo

Comprueba `py -3.12 --version` y `psql --version`. Si `psql` no está en el PATH, añade el directorio `bin` de tu instalación con `set "PATH=C:\Program Files\PostgreSQL\16\bin;%PATH%"`.

```bat
psql -X -h 127.0.0.1 -p 5432 -U postgres -d postgres -W
```

En la consola de PostgreSQL crea el rol y la base local vacía. Elige una contraseña larga con letras, números, guiones o guiones bajos para usarla directamente en la URL.

```sql
CREATE ROLE fyag_local LOGIN;
\password fyag_local
CREATE DATABASE fyag_local OWNER fyag_local ENCODING 'UTF8' TEMPLATE template0;
\q
```

Vuelve a CMD y carga el esquema, los datos de ejemplo y todos los parches SQL (de `04` a `11`) en ese orden.

```bat
set "PGCLIENTENCODING=UTF8"
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U fyag_local -d fyag_local -W -f database/01_schema_ddl.sql -f database/02_seed_data.sql -f database/04_actualizar_historial_compras.sql -f database/05_notas_credito.sql -f database/06_conciliar_guias.sql -f database/07_fechas_obra.sql -f database/08_discrepancias_rn19.sql -f database/09_requerimientos_terreno.sql -f database/10_horas_hojas.sql -f database/11_firma_seed_verificable.sql
```

Los parches `08` a `11` son idempotentes y se pueden volver a ejecutar sin duplicar datos. El parche `11` normaliza en bases ya cargadas la firma de la hoja 1 del seed; el backend también reconoce la fila sintética original, por lo que aplicarlo es opcional para que el comprobante se genere.

Si tu instancia usa otro puerto o base, reemplaza el valor correspondiente también en la URL de Django.

### Entorno y migraciones de Django

```bat
py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r backend\requirements.txt
cd backend
if not exist .env copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
notepad .env
```

Sustituye los marcadores en `backend/.env` por la clave generada y la contraseña de PostgreSQL. Mantén este archivo en tu equipo.

```dotenv
DJANGO_SECRET_KEY=CLAVE_GENERADA
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgresql://fyag_local:CONTRASENA_LOCAL@127.0.0.1:5432/fyag_local?sslmode=disable
```

Comprueba primero que la conexión apunta a `postgresql 127.0.0.1 fyag_local`. Una variable `DATABASE_URL` definida en Windows prevalece sobre la del archivo.

```bat
python manage.py shell -c "from django.db import connection; print(connection.vendor, connection.settings_dict['HOST'], connection.settings_dict['NAME'])"
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:8000
```

Abre `http://127.0.0.1:8000/api/v1/health/` y comprueba que `database_vendor` sea `postgresql` y `database_connected` sea `true`. La cuenta de ejemplo del seed se puede cambiar con `python manage.py changepassword 11111111-1`.

## Exportación de reportes

- `GET /api/v1/reportes/cuadraturas/?format=xlsx` exporta conteos cerrados y enlaza sus ajustes de Cardex. `GET /api/v1/reportes/rentabilidad/?format=xlsx` muestra presupuesto, costo operativo registrado, margen estimado sobre presupuesto y cobros acumulados por obra. Ambos admiten `format=pdf`.

## Ejecución de Pruebas QA
```bash
cd backend
pytest
```
También se incluye la colección Postman lista para importar en `qa/FYAG_Omega_Postman_Collection.json`.

### Pruebas de Compras con PostgreSQL

La suite habitual de pytest usa SQLite. Las pruebas de confirmación e historial de Compras crean sus propios esquemas en una base PostgreSQL de pruebas y los eliminan al terminar. Crea la base desechable desde CMD.

```bat
psql -X -h 127.0.0.1 -p 5432 -U postgres -d postgres -W -c "CREATE DATABASE fyag_qa OWNER fyag_local ENCODING 'UTF8' TEMPLATE template0;"
```

En una ventana de CMD abierta en la raíz del repositorio, sustituye `CONTRASENA_LOCAL` por la contraseña de tu rol PostgreSQL y ejecuta las pruebas con ambas variables apuntando a `fyag_qa`.

```bat
cd backend
set "DATABASE_URL=postgresql://fyag_local:CONTRASENA_LOCAL@127.0.0.1:5432/fyag_qa?sslmode=disable"
set "FYAG_TEST_DATABASE_URL=%DATABASE_URL%"
set "DEBUG=True"
set "ALLOWED_HOSTS=localhost,127.0.0.1,testserver"
..\.venv\Scripts\python.exe -c "import os, unittest, django; os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'; django.setup(); unittest.main(module=None, argv=['unittest', 'app_compras.test_confirmacion', 'app_compras.test_historial_precios'], verbosity=2)"
```


## Backend en el entorno compartido

- Ejecuta los scripts de actualización SQL pendientes (`04` a `10`: compras, fechas de obra, discrepancias RN-19, requerimientos de terreno y horas respaldadas por hojas) sobre la base compartida según su versión y luego `python manage.py migrate --noinput` desde `backend`. Los parches desde `04` son idempotentes y se pueden volver a ejecutar. Las migraciones agregan la clave de idempotencia a las tablas de pagos existentes.
