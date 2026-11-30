# Flujo y guardas

```mermaid
stateDiagram-v2
  [*] --> ASSIGNMENT_IN_PROGRESS
  ASSIGNMENT_IN_PROGRESS --> SCHEDULED: aceptación expresa
  SCHEDULED --> EXECUTED: guardar puntos ejecutados
  SCHEDULED --> IN_EXECUTION: inicio opcional
  IN_EXECUTION --> EXECUTED: guardar puntos ejecutados
  SCHEDULED --> CANCELLATION_IN_PROGRESS
  IN_EXECUTION --> EXECUTION_NOVELTY
  EXECUTION_NOVELTY --> IN_EXECUTION
  EXECUTED --> APPROVALS_PENDING: registrar cualquier aprobación
  APPROVALS_PENDING --> READY_TO_BILL: tres aprobaciones y saldo resuelto
  READY_TO_BILL --> APPROVALS_PENDING: retirar cualquier aprobación
  READY_TO_BILL --> BILLED
  BILLED --> CLOSED
  CANCELLATION_IN_PROGRESS --> CANCELLED
  CANCELLED --> POINTS_RELEASE_PENDING
  POINTS_RELEASE_PENDING --> POINTS_RELEASED
```

El flujo visible tiene cinco pasos: proceso de asignación, asignación aceptada al higienista, ejecución registrada en el control de puntos, revisión del saldo y validación de firma/aprobaciones. Firma cliente, aprobación EIS y aprobación laboratorio se registran con tres casillas independientes. Ninguna presupone las otras: pueden recibirse en cualquiera de los seis órdenes posibles. La aceptación de la asignación y el registro de puntos sincronizan el estado en la misma transacción, incluyendo historial y auditoría. Los registros del procedimiento anterior se conservan como antecedentes; sus controles no bloquean este flujo.

## Guardas

- El usuario debe tener `activity.transition` en el proyecto.
- `expected_version` debe coincidir con la versión persistida; de lo contrario la API responde 409.
- El destino debe estar permitido desde el origen actual.
- El motivo es obligatorio y se limita a texto no vacío.
- Los errores críticos de validación impiden asignar y avanzar a ejecución.
- `SCHEDULED` exige una asignación en estado `ACCEPTED`.
- Guardar puntos ejecutados mayores que cero en una actividad con asignación aceptada la lleva a `EXECUTED`. Cero puntos deja una novedad de ejecución.
- Después de registrar ejecución pueden marcarse las aprobaciones, aunque todavía se esté resolviendo el saldo de puntos. Para facturar o cerrar se exigen las tres casillas y saldo resuelto.
- Marcar una casilla no modifica las otras dos. Desmarcar una aprobación vuelve a dejar la validación pendiente. Cada cambio conserva fecha y auditoría del usuario.
- `PATCH /api/v1/activities/{id}/approvals/{code}` recibe `completed`, `expected_version` y una nota opcional. Los códigos son `CLIENT_SIGNATURE`, `EIS_APPROVAL` y `LAB_APPROVAL`.
- La migración no deduce aprobaciones de los antiguos estados secuenciales; las casillas deben confirmarse con sus soportes.
- Corregir cantidades después de iniciar una aprobación devuelve la actividad a ejecución y deja la aprobación por revisar.
- `CLOSED` se registra después de `BILLED`, con el motivo y el saldo resuelto. Una actividad cerrada no permite editar asignación ni puntos.
- Las reglas pendientes solo producen advertencias; no activan bloqueos.
- Toda transición agrega `activity_status_history` y `audit_events` antes del commit.
- Los estados de cancelación y liberación preservan la actividad; no existe borrado físico en la interfaz.

## Eliminación de actividades

El botón “Eliminar” está disponible en la bandeja y en la ficha para usuarios con capacidad `activity.delete` en el proyecto. Solicita motivo y confirmación. `DELETE /api/v1/activities/{id}` recibe el motivo y la versión esperada y marca el estado `DELETED`, sin borrar la fila, sus soportes, controles, historial ni auditoría. La actividad deja de aparecer en la operación y en todos los totales del resumen. La ficha histórica permanece consultable y rechaza cambios posteriores.

## Plazos

`Deadline` conserva fecha base, fecha objetivo, regla y versión. Un servicio de reloj calcula por separado `remaining_days`, `overdue_days` y el estado `ON_TIME`, `LATE`, `EXEMPT` o `NO_APPROVED_RULE`. La fecha AC importada se marca `LEGACY_SNAPSHOT` y no activa una regla.
