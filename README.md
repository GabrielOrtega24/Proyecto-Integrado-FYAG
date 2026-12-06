# Proyecto [Omega] — Plataforma Integrada LOMT (FYAG)

Sistema ERP Web + Aplicación Móvil PWA para **Frío y Agroindustria SpA (FYAG)** (Chillán, Región de Ñuble), desarrollado en el marco de la asignatura *Proyecto Integrado (TIHV43)* — Grupo D (Gabriel Ortega, Diego Márquez, Esteban Muñoz, Vicente Cacerez).

## Arquitectura y Despliegue Cloud
- **Backend API REST**: Python 3.12 + Django 5.1.3 + Django REST Framework + SimpleJWT + Argon2id (`Render Cloud Free`).
- **Base de Datos Relacional + Documental**: PostgreSQL 16 (24 tablas en 3FN + columnas `JSONB` con índices `GIN`, triggers antifraude RN-01 y reversión automática de Notas de Crédito RN-13) alojada en **Neon Cloud**.
- **Almacenamiento No Estructurado y Offline**: Bucket privado `fyag-evidencias` (S3-compatible) + `IndexedDB` en PWA Móvil.
- **URL API Publicada**: `https://proyecto-integrado-fyag.onrender.com/api/v1/health/`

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

## Ejecución de Pruebas QA
```bash
cd backend
pytest
```
También se incluye la colección Postman lista para importar en `qa/FYAG_Omega_Postman_Collection.json`.
