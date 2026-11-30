# Modelo de dominio

## Contexto implementado

Todos los agregados usan UUID. Los timestamps son UTC; las fechas operativas se presentan en `America/Bogota`. NIT, OPS, números de actividad, teléfonos y códigos son texto. Dinero usa `NUMERIC(18,2)`.

```mermaid
erDiagram
  ORGANIZATION ||--o{ PROJECT : contiene
  PROJECT ||--o{ CONTRACT : usa
  PROJECT ||--o{ PROJECT_MEMBERSHIP : autoriza
  USER ||--o{ PROJECT_MEMBERSHIP : pertenece
  ROLE ||--o{ PROJECT_MEMBERSHIP : asigna
  ROLE }o--o{ PERMISSION : concede
  PROJECT ||--o{ AUTHORIZATION_ORDER : recibe
  PROJECT ||--o{ CLIENT_COMPANY : atiende
  CLIENT_COMPANY ||--o{ SITE : tiene
  CLIENT_COMPANY ||--o{ CONTACT : relaciona
  PROJECT ||--o{ ACTIVITY_CATALOG_ITEM : cataloga
  ACTIVITY_CATALOG_ITEM ||--o{ TARIFF_VERSION : versiona
  AUTHORIZATION_ORDER ||--o{ SERVICE_ACTIVITY : autoriza
  CLIENT_COMPANY ||--o{ SERVICE_ACTIVITY : solicita
  SITE ||--o{ SERVICE_ACTIVITY : ubica
  ACTIVITY_CATALOG_ITEM ||--o{ SERVICE_ACTIVITY : clasifica
  IMPORT ||--o{ IMPORT_ROW : contiene
  IMPORT_ROW ||--o{ IMPORT_ISSUE : reporta
  IMPORT_ROW ||--o| SERVICE_ACTIVITY : origina
  SERVICE_ACTIVITY ||--o{ ACTIVITY_STATUS_HISTORY : registra
  SERVICE_ACTIVITY ||--o{ DEADLINE : controla
  SERVICE_ACTIVITY ||--o{ ACTIVITY_PROCEDURE_TASK : ejecuta
  PROCEDURE_STEP_TEMPLATE ||--o{ ACTIVITY_PROCEDURE_TASK : define
  SERVICE_ACTIVITY ||--o{ ACTIVITY_CLOSURE_CHECK : verifica
  CLOSURE_CRITERION_TEMPLATE ||--o{ ACTIVITY_CLOSURE_CHECK : define
  PROJECT ||--o{ ADVISOR_PROFILE : habilita
  ADVISOR_PROFILE ||--o{ ACTIVITY_ASSIGNMENT : recibe
  SERVICE_ACTIVITY ||--o| ACTIVITY_ASSIGNMENT : programa
  PROJECT ||--o{ BUSINESS_RULE : configura
  USER ||--o{ AUDIT_EVENT : ejecuta
  ATTACHMENT }o--|| PROJECT : almacena
```

## Límites modulares

- `auth`: usuarios, roles, permisos, membresías, tokens y hash Argon2id.
- `projects`: organización, proyecto y contrato.
- `catalog`: actividades, tarifas y reglas versionadas.
- `intake`: autorizaciones, empresas, sedes, contactos y actividades.
- `imports`: archivo, filas, incidencias, previsualización y confirmación.
- `workflow`: estados, guardas, transiciones, plazos e historial.
- `procedure`: plantilla interna versionada, tareas por actividad y criterios de cierre.
- `operations`: asesores, aceptación y programación en hora UTC con presentación Bogotá.
- `documents`: soportes internos vinculados a actividad, control o criterio.
- `audit`: eventos append-only y metadatos de solicitud.
- `dashboard`: consultas de lectura agregadas.

## Invariantes implementadas

- Una fila confirmada produce como máximo una actividad por `import_row_id`.
- Un hash confirmado solo puede existir una vez por proyecto.
- Una transición exige permiso, origen permitido, motivo y `expected_version`.
- Una transición y sus eventos de historial/auditoría se confirman en una transacción.
- Una regla `PENDING_VALIDATION` no bloquea operaciones.
- El valor original, la hoja, fila y celdas de origen permanecen asociados al lote.
- Costos y tarifas importados son snapshots y no cambian con nuevas versiones.
- Una actividad nativa o migrada recibe exactamente una instancia por control vigente.
- El procedimiento base contiene 12 etapas, 94 controles activos y 16 criterios de cierre.
- Las actividades históricas distinguen controles reconstruidos (`MIGRATED`) de verificaciones nuevas.
- Un soporte se vincula a una entidad de la misma actividad y se registra en auditoría.

## Extensiones especializadas

El motor de procedimiento permite ejecutar y evidenciar todas las actividades desde ahora. Como evolución se pueden normalizar subdominios que hoy se documentan en el control: inventario y calibración, cadena de custodia, versiones de informe, observaciones, cuentas, órdenes y facturas. Estas extensiones referenciarán `service_activities` y mantendrán la auditoría append-only.
