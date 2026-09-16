# Flujo y guardas

```mermaid
stateDiagram-v2
  [*] --> RECEIVED
  RECEIVED --> VALIDATION_PENDING
  VALIDATION_PENDING --> READY_TO_ASSIGN: validación sin errores críticos
  READY_TO_ASSIGN --> ASSIGNMENT_IN_PROGRESS
  ASSIGNMENT_IN_PROGRESS --> SCHEDULED: aceptación expresa
  SCHEDULED --> IN_EXECUTION
  SCHEDULED --> CANCELLATION_IN_PROGRESS
  IN_EXECUTION --> ACTA_PENDING
  IN_EXECUTION --> EXECUTION_NOVELTY
  EXECUTION_NOVELTY --> IN_EXECUTION
  ACTA_PENDING --> REPORT_PENDING
  REPORT_PENDING --> INTERNAL_REVIEW
  INTERNAL_REVIEW --> CORRECTION_PENDING
  CORRECTION_PENDING --> INTERNAL_REVIEW
  INTERNAL_REVIEW --> EXTERNAL_APPROVAL_PENDING
  EXTERNAL_APPROVAL_PENDING --> READY_TO_BILL
  READY_TO_BILL --> BILLED
  BILLED --> CLOSED
  CANCELLATION_IN_PROGRESS --> CANCELLED
  CANCELLED --> POINTS_RELEASE_PENDING
  POINTS_RELEASE_PENDING --> POINTS_RELEASED
```

La tabla de transiciones se combina con el procedimiento interno. Cada actividad dispone de 12 etapas, 97 controles y 16 criterios de cierre. Las actividades históricas reconstruyen como `MIGRATED` los controles anteriores al estado importado; los controles siguientes continúan pendientes y se gestionan normalmente.

## Guardas

- El usuario debe tener `activity.transition` en el proyecto.
- `expected_version` debe coincidir con la versión persistida; de lo contrario la API responde 409.
- El destino debe estar permitido desde el origen actual.
- El motivo es obligatorio y se limita a texto no vacío.
- Los errores críticos de validación impiden avanzar a `READY_TO_ASSIGN`.
- Las transiciones de hito exigen los controles previos en `COMPLETED`, `NOT_APPLICABLE` o `MIGRATED`.
- `SCHEDULED` exige una asignación en estado `ACCEPTED`.
- `CLOSED` exige los 97 controles aplicables y los 16 criterios de cierre verificados o justificados.
- Completar controles críticos exige describir el soporte; también se puede almacenar el archivo dentro del SIG.
- Las reglas pendientes solo producen advertencias; no activan bloqueos.
- Toda transición agrega `activity_status_history` y `audit_events` antes del commit.
- Los estados de cancelación y liberación preservan la actividad; no existe borrado físico en la interfaz.

## Compuertas por hito

| Destino | Procedimiento exigido |
|---|---|
| `READY_TO_ASSIGN` | Etapas 1 y 2 |
| `ASSIGNMENT_IN_PROGRESS` | Etapas 1 a 3 |
| `SCHEDULED` | Etapas 1 a 4 y asignación aceptada |
| `IN_EXECUTION` | Etapas 1 a 5 |
| `ACTA_PENDING` | Etapas 1 a 6 |
| `EXTERNAL_APPROVAL_PENDING` | Etapas 1 a 7 |
| `READY_TO_BILL` | Etapas 1 a 9 |
| `BILLED` | Etapas 1 a 11 |
| `CLOSED` | Etapas 1 a 12 y criterios de cierre |

## Plazos

`Deadline` conserva fecha base, fecha objetivo, regla y versión. Un servicio de reloj calcula por separado `remaining_days`, `overdue_days` y el estado `ON_TIME`, `LATE`, `EXEMPT` o `NO_APPROVED_RULE`. La fecha AC importada se marca `LEGACY_SNAPSHOT` y no activa una regla.
