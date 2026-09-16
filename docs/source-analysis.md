# Análisis de fuentes heredadas

Fecha de inspección: 2026-09-11. El análisis fue de solo lectura sobre los dos adjuntos entregados. No se copiaron filas, datos identificables ni tarifas al repositorio.

## Base de programación

El libro contiene seis hojas. `BASE DE PROGRAMACIÓN` ocupa A1:AI26 y tiene 35 encabezados. La tabla nativa `BASEPROGRAMACION` empieza en B1:AI26, por lo que deja por fuera `REGISTRO AUTORIZACION` en A. El importador lee la fila real de encabezados y no usa el rango de tabla como límite.

Conciliación estructural y agregada:

| Control | Resultado observado |
| --- | ---: |
| Filas operativas | 25 |
| NIT distintos | 21 |
| Códigos de actividad usados | 8 |
| Puntos | 264 |
| Ingreso Positiva escrito | COP 20.471.433 |
| Costo OCA escrito | COP 9.201.000 |
| Estado legado `PROGRAMADA` | 25 filas |

Los totales solo sirven como prueba de conciliación del adjunto concreto. No son semillas ni reglas comerciales.

Hallazgos:

- `PROGRAMACION` es un nombre definido roto con `#REF!`.
- `TARIFAS FINAL ASESOR` usa A:G como catálogo candidato; H:Q mezcla 29 fórmulas auxiliares y contiene referencias rotas en H23 y H24.
- El catálogo contiene cuatro diferencias entre puntos declarados y mínimo escrito:
  `H-PA-PGPEL-AC-56` (4 frente a 8), `H-PA-PGPEL-AC-564` (2 frente a 3),
  `H-PA-PGPEL-AC-566` (3 frente a 4) y `H-PA-7-AC-96` (1 frente a 4).
- Los importes en AA y AB requieren normalización de `$`, espacios ordinarios/no separables y separadores colombianos.
- AC contiene una fecha límite legada calculada con siete días. Se conserva como snapshot, no como política aprobada.
- AD mezcla días restantes y mora mediante `TODAY()`. El servidor calcula métricas separadas con reloj inyectable.
- G concentra varios conceptos operativos. Se preserva en `legacy_status_raw` y se mapea a estados/subestados separados.
- AE está vacío en las 25 filas inspeccionadas y su semántica es ambigua.
- El archivo termina en AI; no existe AJ.
- En las 25 filas faltan `REGISTRO AUTORIZACION`, `No. Act`, `ID`, `REPORTING`, `OBSERVACIONES` y `ESTADO`. No se transforman en ceros ni se ocultan: generan incidencias y calidad `NEEDS_REVIEW` cuando corresponda.
- Las tarifas F/G conservan interpretación provisional y no se completan con valores inventados.

## Procedimiento

El libro contiene tres hojas y tablas nativas completas:

- `Procedimiento Positiva`: 97 registros, A1:O98.
- `Criterios de cierre`: 16 criterios, A1:D17.
- `Decisiones por validar`: 8 decisiones, A1:F9.

Distribución del procedimiento:

| Etapa | Registros |
| --- | ---: |
| 1. Recepción y validación | 12 |
| 2. Registro en bases | 18 |
| 3. Selección del asesor | 10 |
| 4. Programación y asignación | 13 |
| 5. Seguimiento previo | 3 |
| 6. Ejecución | 9 |
| 7. Informe y cargue | 11 |
| 8. Aprobación | 8 |
| 9. Estado | 2 |
| 10. Cuentas de cobro | 5 |
| 11. Facturación Positiva | 3 |
| 12. Cierre | 3 |

El campo `Paso` va de 1 a 103, duplica 21, 23, 24 y 44, omite números y no mantiene siempre el orden de etapa. Solo se conserva como `legacy_step_number`; los identificadores técnicos son UUID.

## Respuesta de diseño

- Importación en dos fases, con hash, procedencia y operación transaccional/idempotente.
- Datos maestros y tarifas versionados; cada actividad conserva snapshots históricos.
- Incidencias con severidad, código y localización. Los faltantes críticos bloquean la fila; los demás permiten importación en revisión.
- Reglas pendientes visibles, simulables e inactivas para guardas definitivas.
- Estados separados, historial inmutable, auditoría append-only y versión optimista por actividad.
- El mapeo inicial de estados heredados se persiste por proyecto y puede revisarse con permisos de
  catálogo; no queda fijado dentro del Excel.
- Los originales nunca se modifican ni se almacenan en Git.
