# SIG Positiva

SIG Positiva reemplaza la operación diaria sobre Excel por un flujo transaccional nativo, con programación, procedimiento, soportes, historial y auditoría en PostgreSQL.

## Alcance de esta iteración

- Inicio de sesión local con Argon2id y permisos por capacidad.
- Alta directa de actividades, empresas, sedes, contactos, autorizaciones y catálogo.
- Las 12 etapas y los 94 controles activos del procedimiento se crean automáticamente por actividad.
- Los 16 criterios de cierre funcionan como compuerta formal antes de cerrar.
- Directorio de asesores, aceptación, fecha, horario y lugar de la programación.
- Reasignación o desasignación de asesores sin borrar el historial operativo.
- Catálogo interno de equipos OCA y freelance con alertas de calibración a dos meses, un mes y una semana.
- Soportes documentales guardados dentro del volumen administrado por el SIG.
- Dashboard, bandeja paginada, detalle, progreso y transición con control de versión.
- Catálogo y reglas de negocio pendientes en modo de consulta/revisión.
- Ocho roles iniciales y mapeos administrables de estado legado a etapa/subestado.
- Base de programación inicial incorporada en PostgreSQL y gestionada de forma nativa.
- PostgreSQL 18, FastAPI y React ejecutados con Docker Compose.

La operación del procedimiento no depende de Excel, ALISSTA, correo ni carpetas externas. Si una comunicación, aprobación o soporte se origina fuera del SIG, su gestión, resultado y archivo deben registrarse en el control correspondiente. Las integraciones automáticas con terceros son ampliaciones opcionales, no requisitos para operar.

## Requisitos

- Git.
- Docker Desktop con Docker Compose v2.
- Puertos locales 5173, 8000 y 5432 disponibles.

## Inicio rápido

1. Copie `.env.example` como `.env` y cambie `POSTGRES_PASSWORD` y `JWT_SECRET`.
2. Ejecute `docker compose config`.
3. Ejecute `docker compose up --build`.
4. En otra terminal, cree un administrador:

   `docker compose run --rm api python -m app.cli create-admin --email admin@example.test`

   El comando solicita la contraseña de forma interactiva si no se define `ADMIN_PASSWORD` en un entorno local seguro.

5. Abra `http://localhost:5173`. La API queda en `http://localhost:8000` y OpenAPI en `http://localhost:8000/docs`.

Los archivos cargados se guardan en un volumen local. PostgreSQL usa un volumen persistente; `docker compose down` no elimina datos. `docker compose down -v` sí elimina los volúmenes y solo debe usarse de forma deliberada.

## Comandos

- `make up`: construir y levantar el entorno.
- `make down`: detener servicios sin eliminar volúmenes.
- `make logs`: seguir logs.
- `make migrate`: aplicar migraciones.
- `make test`: ejecutar pruebas backend y frontend.
- `make lint`: ejecutar lint y tipos.
- `make seed-demo`: cargar datos sintéticos.
- `make create-admin`: crear el administrador inicial.

En Windows sin `make`, ejecute los comandos equivalentes definidos en `Makefile`.

## Operación nativa

El menú principal permite crear una actividad, administrar el equipo asesor y consultar los equipos de medición. Al crearla se instancian 94 controles activos y 16 criterios de cierre. Cada control admite estado, nota, evidencia textual y archivo interno; los cambios generan auditoría. La asignación aceptada y los controles terminados o justificados habilitan las transiciones posteriores.

## Migración histórica

La base de programación y el catálogo de equipos ya fueron incorporados a PostgreSQL. El alta, la asignación, la programación, la ejecución, el seguimiento, la aprobación, el cierre y la consulta de calibraciones se realizan directamente en el SIG, sin volver a cargar archivos externos.

Los libros originales y cualquier dato personal o comercial se mantienen fuera de Git por `.gitignore`.

## Estructura

- `backend/app/modules`: autenticación, alta, procedimiento, soportes, asignación, flujo, dashboard, catálogo y migración.
- `backend/migrations`: esquema gestionado por Alembic.
- `frontend/src`: navegación, páginas y cliente HTTP.
- `docs`: análisis de fuentes, modelo, flujo, decisiones y ADR.

Consulte [docs/source-analysis.md](docs/source-analysis.md), [docs/domain-model.md](docs/domain-model.md) y [docs/workflow.md](docs/workflow.md) para el detalle funcional.
