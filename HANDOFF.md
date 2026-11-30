# Entrega técnica y migración de SIG Positiva

Última actualización: 30 de noviembre de 2026.

## Propósito

Este documento permite entregar el desarrollo a otro integrante sin depender del historial
privado de chats. Resume el estado del repositorio, las decisiones que no deben romperse y el
procedimiento seguro para poner el sistema en marcha en otro equipo.

El código y los chats se gestionan por separado. Los chats no forman parte del repositorio y no
deben copiarse mediante carpetas de credenciales, perfiles de usuario ni archivos internos de
Codex. Cuando una conversación contenga una decisión que deba conservarse, se debe convertir en
documentación revisada dentro de `docs/`, sin incluir datos personales, secretos ni transcripciones
sin depurar.

## Alerta antes de migrar

El repositorio no está listo para migrarse mediante un simple clon del último commit.

Al iniciar esta revisión, antes de agregar `HANDOFF.md`, la rama `main` apuntaba al commit
`1b850c1` y tenía 103 rutas con cambios locales: 53 modificadas y 50 sin seguimiento. Entre los
cambios locales hay aproximadamente 4.300 líneas agregadas, migraciones nuevas y funcionalidad que
no existe en el último commit.

Por lo tanto:

- No se debe borrar, reiniciar ni reemplazar este árbol de trabajo.
- No se debe entregar solamente el commit `1b850c1`.
- No se debe ejecutar `git reset --hard`, `git clean` ni comandos equivalentes.
- Antes de copiar o publicar, se deben revisar y confirmar los cambios locales mediante el flujo Git
  habitual del responsable.
- Un `git bundle` o un clon solo incluirá los cambios que ya hayan sido confirmados.

Comandos de diagnóstico que se deben volver a ejecutar justo antes de la entrega:

```powershell
git status --short --branch
git diff --stat
git diff --check
git log --oneline -8
git remote -v
```

## Resumen del sistema

SIG Positiva reemplaza la operación diaria basada en Excel por un flujo transaccional con
trazabilidad en PostgreSQL.

| Componente | Tecnología o regla |
| --- | --- |
| Arquitectura | Monolito modular |
| Backend | Python 3.14, FastAPI 0.141.1, SQLAlchemy y Alembic |
| Base de datos | PostgreSQL 18; no usar SQLite como sustituto |
| Frontend | React 19, TypeScript 5.9, Vite 8 y pnpm 11 |
| Despliegue local | Docker Compose |
| API | Rutas versionadas bajo `/api/v1` |
| Autorización | Capacidades y pertenencia al proyecto |
| Zona funcional | `America/Bogota` |
| Persistencia temporal | Timestamps en UTC |
| Dinero | `Decimal`/`NUMERIC`; nunca `float` |
| Identificadores externos | Texto, incluso NIT, OPS, teléfonos y códigos |
| Borrado operativo | Anulación o estado; no borrado físico desde la interfaz |
| Historial y auditoría | Append-only |

Las reglas pendientes permanecen con `is_active=false` hasta su aprobación administrativa. No
deben bloquear operaciones ni activarse por inferencia del desarrollador.

## Estructura relevante

```text
Positiva/
├── AGENTS.md                 Convenciones obligatorias para agentes y desarrollo
├── README.md                 Alcance, inicio rápido y comandos habituales
├── compose.yaml              Entorno local: PostgreSQL, migraciones, API y frontend
├── compose.prod.example.yaml Ejemplo de ajustes para despliegue
├── .env.example              Variables sin secretos reales
├── backend/
│   ├── app/                  API, dominio y módulos
│   ├── migrations/           Revisiones Alembic
│   └── tests/                Pruebas unitarias e integración PostgreSQL
├── frontend/
│   ├── src/                  Aplicación React
│   └── e2e/                  Pruebas Playwright
└── docs/                     Modelo, flujo, decisiones, contratos y ADR
```

Módulos principales del backend:

- `auth`: autenticación, roles, capacidades y membresías.
- `intake`: empresas, sedes, contactos, autorizaciones y actividades.
- `operations`: asignación, aceptación y programación.
- `procedure`: controles operativos y criterios de cierre.
- `workflow`: estados, guardas, transiciones, historial y auditoría.
- `documents`: soportes internos y descarga autenticada.
- `advisors`: equipo asesor y documentos profesionales.
- `equipment`: inventario, custodia y alertas de calibración.
- `reports`: entrega, versiones PDF y revisión de calidad.
- `catalog`: catálogo administrable y reglas de negocio.
- `dashboard`: agregados de consulta.
- `imports`: previsualización y confirmación de importaciones históricas.

## Estado funcional encontrado en el árbol local

El árbol local contiene trabajo nuevo o ampliado para:

- alta, edición, búsqueda y eliminación lógica de actividades;
- asignación y desasignación de asesores con trazabilidad;
- registro de puntos ejecutados, resolución de saldos y aprobaciones independientes;
- directorio de asesores, edición y soportes profesionales en PDF;
- inventario de equipos, custodia, estado operativo y alertas de calibración;
- seguimiento de informes, fechas de entrega, versiones documentales y calidad;
- catálogo de actividades, mínimos operativos/técnicos y habilitación;
- vista previa y descarga autenticada de soportes;
- dashboard y bandejas con nuevos agregados y filtros;
- eliminación de actividades mediante estado `DELETED`, sin borrar historial;
- pruebas backend, frontend y E2E relacionadas con estos flujos.

Este trabajo está presente en el árbol, pero no debe considerarse una versión entregada hasta que
se confirme en Git y pase la verificación completa.

Las migraciones Alembic presentes van de `0001_initial_core.py` a
`0012_catalog_management.py`. Las revisiones `0006` a `0012` forman parte de los cambios locales
sin seguimiento observados durante esta entrega; deben incluirse en el commit de migración.

### Inconsistencia documental pendiente

`frontend/CONTRATOS_PENDIENTES.md` afirma que varios contratos de asesores e inventario todavía no
existen, pero el árbol local ya contiene rutas y documentación para esas operaciones. Antes de
considerar cerrada la entrega, se debe reconciliar o retirar ese archivo para que no contradiga a
`docs/advisors-equipment-api.md` ni al código actual.

## Documentación que debe leer el nuevo responsable

Orden recomendado:

1. `AGENTS.md`: reglas obligatorias de seguridad, datos, diseño y verificación.
2. `README.md`: alcance e inicio rápido.
3. `docs/domain-model.md`: agregados, límites modulares e invariantes.
4. `docs/workflow.md`: estados, guardas, aprobaciones y eliminación lógica.
5. `docs/reports.md`: entrega y auditoría de calidad de informes.
6. `docs/advisors-equipment-api.md`: contratos de asesores e inventario.
7. `docs/catalog.md`: administración del catálogo.
8. `docs/pending-decisions.md`: reglas que continúan inactivas.
9. `docs/adr/`: decisiones de arquitectura, PostgreSQL y almacenamiento.
10. `docs/backlog.md`: evolución posterior.

## Decisiones e invariantes que no se deben romper

- PostgreSQL es la única base principal y de integración.
- Cada escritura sensible debe validar proyecto, capacidad y, cuando corresponda,
  `expected_version`.
- Las transiciones, su historial y la auditoría se confirman en la misma transacción.
- Una regla pendiente puede mostrarse como advertencia, pero no bloquear una operación.
- Una actividad se conserva aunque se cancele o elimine desde la interfaz.
- Los soportes pertenecen al mismo proyecto y actividad que la entidad relacionada.
- Los nombres originales de archivos son metadatos, no rutas físicas confiables.
- Los cambios de catálogo no reescriben snapshots históricos.
- Las tres aprobaciones de facturación son independientes.
- La revisión de calidad del informe es independiente de su entrega y de las aprobaciones.
- Las fechas funcionales se interpretan en Bogotá y los timestamps se persisten en UTC.
- Los mensajes funcionales y la interfaz se escriben en español; los identificadores internos, en
  inglés.

## Datos y secretos que no se migran con Git

Nunca se deben agregar al repositorio:

- `.env` ni secretos JWT;
- contraseñas, tokens, llaves SSH o credenciales de servicios;
- volúmenes PostgreSQL o copias de una base real;
- el volumen de soportes `storage/`;
- Excel, CSV u otras cargas reales;
- NIT, nombres, teléfonos, correos, tarifas o documentos reales;
- archivos internos de perfiles de Codex, ChatGPT o el sistema operativo;
- reportes de Playwright, cachés, entornos virtuales o dependencias instaladas.

`.gitignore` cubre las rutas y extensiones habituales, pero no reemplaza una revisión manual. Los
fixtures, pruebas y semillas deben seguir siendo sintéticos.

Si se autoriza migrar datos operativos reales, esa tarea se debe tratar como una migración separada:
respaldo consistente de PostgreSQL y del almacenamiento documental, cifrado, control de acceso,
verificación de integridad y eliminación segura de copias temporales. Esos respaldos nunca deben
pasar por Git ni adjuntarse a chats.

## Preparación en el equipo de origen

El versionado, las ramas y la publicación se realizan mediante el flujo Git habitual del responsable
actual. Este documento no prescribe una estrategia de ramas.

Antes de entregar la versión elegida:

1. Cerrar o pausar cambios de código mientras se prepara la entrega.
2. Revisar `git status --short` línea por línea.
3. Confirmar que los archivos nuevos esperados, especialmente las migraciones `0006`–`0012`, estén
   incluidos en la versión entregada.
4. Revisar que no haya datos o secretos bajo seguimiento.
5. Ejecutar la verificación completa descrita más adelante.
6. Identificar el commit o tag exacto que debe usar el compañero.
7. Comprobar esa versión desde una clonación limpia.

## Puesta en marcha en el equipo de destino

### Requisitos

- Git.
- Docker Desktop con Docker Compose v2.
- Puertos 5173, 8000 y 5432 disponibles.
- Acceso al repositorio privado o al medio cifrado de entrega.
- ChatGPT/Codex instalado solo si el compañero va a usarlo; debe iniciar sesión con su propia
  cuenta.

### Inicio limpio recomendado

```powershell
git clone <URL-DEL-REPOSITORIO-PRIVADO> Positiva
Set-Location Positiva
git switch <RAMA-DE-ENTREGA>
Copy-Item .env.example .env
```

Editar `.env` y reemplazar, como mínimo, `POSTGRES_PASSWORD` y `JWT_SECRET` por valores nuevos. No
reutilizar secretos del equipo anterior.

Validar y levantar:

```powershell
docker compose config
docker compose up --build
```

Crear un administrador local sintético en otra terminal:

```powershell
docker compose run --rm api python -m app.cli create-admin --email admin@example.test
```

Direcciones locales:

- Interfaz: `http://localhost:5173`
- API: `http://localhost:8000`
- OpenAPI: `http://localhost:8000/docs`
- Salud: `http://localhost:8000/health`

Para datos de demostración, usar únicamente la semilla sintética:

```powershell
docker compose run --rm api python -m app.cli seed-demo
```

`docker compose down` detiene el entorno sin eliminar sus volúmenes. `docker compose down -v`
elimina la base local y los soportes del volumen; solo debe ejecutarse de forma deliberada cuando
la pérdida sea aceptable.

## Verificación obligatoria

No declarar una prueba como ejecutada si Docker, PostgreSQL o la dependencia correspondiente no
están disponibles.

### Backend

```powershell
docker compose run --rm api ruff check app tests
docker compose run --rm api mypy app
docker compose run --rm api pytest
```

Las pruebas marcadas como integración deben usar una instancia PostgreSQL de pruebas mediante
`TEST_DATABASE_URL`; no usar SQLite ni la base con datos operativos.

### Frontend

```powershell
docker compose run --rm web pnpm run lint
docker compose run --rm web pnpm test
docker compose run --rm web pnpm run build
```

### Entorno y flujo completo

```powershell
docker compose config
docker compose up --build
Set-Location frontend
pnpm run test:e2e
```

Al crear este documento solo se ejecutó `docker compose config --quiet`, con resultado correcto.
No se ejecutaron Ruff, mypy, pytest, Vitest, build ni Playwright como parte de esta tarea de
documentación.

## Traspaso de contexto de los chats

Los chats privados no deben convertirse en un requisito para mantener el sistema. Para cada chat
que contenga información útil:

1. Extraer únicamente la decisión, restricción, resultado verificable o pendiente.
2. Eliminar nombres, correos, NIT, rutas personales, tokens, datos reales y contenido irrelevante.
3. Contrastar el resumen con el código y las pruebas actuales.
4. Guardarlo en el documento funcional o ADR correspondiente.
5. Si aún no hay una ubicación definitiva, crear una nota breve en `docs/` con fecha, estado y
   responsable de validación; no copiar la conversación completa.

El nuevo integrante debe iniciar chats nuevos desde la carpeta clonada. `AGENTS.md`, este documento
y `docs/` aportan el contexto durable. No se deben compartir contraseñas de ChatGPT ni copiar
carpetas como `.codex` o `AppData` para intentar transferir sesiones.

## Criterios de aceptación de la entrega

La migración se considera completa cuando:

- todo el trabajo esperado está confirmado y existe un commit o tag de entrega identificable;
- una clonación limpia contiene las migraciones y archivos nuevos;
- no hay secretos ni datos reales bajo seguimiento de Git;
- `docker compose config` es válido en el equipo de destino;
- los servicios levantan y la migración Alembic llega a la revisión esperada;
- el administrador local puede iniciar sesión;
- backend, frontend, integración PostgreSQL y E2E tienen resultados registrados;
- el responsable nuevo conoce las reglas pendientes y la inconsistencia documental indicada;
- los chats anteriores dejaron de ser necesarios para comprender las decisiones vigentes.

## Primer objetivo del nuevo responsable

Antes de implementar nuevas funcionalidades, debe estabilizar la entrega local: reconciliar
`frontend/CONTRATOS_PENDIENTES.md`, confirmar todos los cambios pendientes, ejecutar la matriz de
verificación completa y registrar cualquier fallo real sin ocultarlo ni sustituir PostgreSQL por
SQLite.
