# Mapeo de importación

## Estrategia

El parser normaliza encabezados únicamente para compararlos: elimina espacios extremos y no separables, compacta espacios, convierte a mayúsculas y retira tildes. Conserva encabezado y valor originales en `import_rows.raw_data` y conserva coordenadas en cada incidencia.

El parser lee la fila 1 completa hasta AI; no confía en `BASEPROGRAMACION`, que empieza en B. Rechaza extensiones distintas de `.xlsx`, limita tamaño, calcula SHA-256 y carga el libro sin ejecutar macros ni fórmulas.

## Campos A:AI

| Origen | Destino |
| --- | --- |
| A REGISTRO AUTORIZACION | `authorization_record` |
| B OPS | `authorization_order.legacy_ops` |
| C No. Act | `external_activity_number` |
| D FECHA AUTORIZACIÓN | `authorization_date` |
| E SUCURSAL | `branch_legacy` |
| F ID | `external_activity_id` |
| G ESTADO DEL ACTA | `legacy_status_raw` y mapeo de flujo |
| H NIT | `client_company.tax_id` |
| I RAZON SOCIAL | `client_company.legal_name` |
| J CIUDAD | `site.city` |
| K MUNICIPIO | `site.municipality_legacy` |
| L ASESOR | `advisor_legacy` |
| M FECHA DE PROGRAMACIÓN | `scheduled_date` |
| N HORARIO | `scheduled_time_legacy` |
| O REPORTING | `reporting_legacy` |
| P PROGRAMACIÓN 2 | `programming_batch_legacy` |
| Q:S EIS | contacto EIS y datos como texto |
| T COD. ACTIVIDAD | `activity_catalog_item.code` |
| U ACTIVIDAD | `description_snapshot` |
| V PUNTO ORDEN DE SERVICIO | `authorized_points` |
| W:X PERSONA CONTACTO | contacto empresa y teléfono como texto |
| Y OBSERVACIONES | `legacy_notes` |
| Z MEDICIÓN CON EQUIPOS OCA | `equipment_source_legacy` |
| AA COSTO COMPLETO POSITIVA | `positive_income_snapshot` |
| AB COSTO COMPLETO OCA | `oca_cost_snapshot` |
| AC FECHA ESTIMADA DE CARGUE | `legacy_upload_deadline` |
| AD No. DIAS | ignorado como autoridad; métrica recalculada |
| AE ESTADO | `secondary_legacy_status` |
| AF:AI | snapshots administrativos legados |

No existe AJ. Los campos administrativos nuevos se modelarán por entidad, no por letra.

## Catálogo A:G

Se importan código, descripción, puntos/mínimo y los importes disponibles. El total mínimo se recalcula. Las dos tarifas de asesor se nombran `WITHOUT_OWN_EQUIPMENT` y `WITH_OWN_EQUIPMENT` con estado `PROVISIONAL`. No se inventan tarifas faltantes. H:Q se excluye y deja incidencias del lote.

## Severidades e idempotencia

- `ERROR`: la fila no se puede identificar o interpretar; no se confirma esa fila.
- `WARNING`: permite confirmar como `NEEDS_REVIEW`.
- `INFO`: procedencia o decisión que no requiere corrección inmediata.

La clave primaria de idempotencia es proyecto + SHA-256 para un lote confirmado. Cada actividad tiene además `import_row_id` único. Si no existe clave externa completa, `file_hash + sheet + row` queda como clave provisional y genera advertencia de conciliación.

