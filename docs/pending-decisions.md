# Decisiones de negocio pendientes

Estas reglas se siembran con estado `PENDING_VALIDATION`, versión 1 e `is_active=false`. Pueden mostrarse como advertencia o simulación, pero no bloquear operaciones.

| Clave | Propuesta | Unidad/calendario |
| --- | --- | --- |
| `COMMISSION_ACCEPTANCE_LIMIT` | 30 | minutos/calendario |
| `INITIAL_REPORT_DELIVERY` | 5, frente a “semana siguiente” | días/calendario |
| `REPORT_CORRECTION_LIMIT` | 24 | horas/calendario |
| `REPORT_CORRECTION_OWNER` | Higienista ajusta; OCA valida | texto |
| `HEADQUARTERS_FINAL_APPROVAL` | Después de cliente/EIS | hito |
| `OVERDUE_ASSIGNMENT_BLOCK` | No asignar comisiones mayores a 3 mediciones | puntos/condición |
| `SAMPLES_EQUIPMENT_RETURN` | 24 después del retorno | horas/calendario |
| `OFFICIAL_TECHNICAL_MINIMUMS` | Matriz oficial | catálogo versionado |

Para aprobar una regla se requiere aprobador, fuente, vigencia y nueva versión. La activación futura debe registrar auditoría y evaluar el impacto sin reescribir snapshots históricos.

