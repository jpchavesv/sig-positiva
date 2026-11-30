# Seguimiento de informes

Cada actividad con puntos ejecutados tiene un único informe. Registrar o corregir
la ejecución crea su seguimiento de forma idempotente. La ficha de la actividad
enlaza al informe y presenta Firmas y aprobaciones inmediatamente después del
control de puntos. Las tres aprobaciones son independientes y obligatorias para
facturar; la revisión de calidad del informe se gestiona en el módulo Informes.

## Entrega

- Fecha base: fecha real de ejecución, editable en control de puntos.
- Aviso: ejecución + 3 días calendario.
- Vencimiento: al finalizar ejecución + 5 días calendario.
- Zona funcional: America/Bogota; auditoría persistida en UTC.
- Entregar detiene los avisos de entrega. Se conserva si fue entregado tarde.
- Registrar entrega exige fecha y referencia documental; adjuntar PDF es opcional.
- Los PDF se guardan como versiones inmutables; se pueden descargar las anteriores.
- La bandeja y el contador del menú actualizan sus alertas cada minuto mientras
  la aplicación está abierta y al recuperar el foco.
- Entrega y calidad tienen indicadores, filtros y columnas independientes. Se
  puede auditar sin registrar entrega; aprobar calidad no marca el informe entregado.
- Corregir la entrega no cambia los resultados de calidad ni descarta una auditoría
  que esté en edición. Una nueva versión PDF sí exige revisar nuevamente su calidad.

Las actividades históricas sin fecha real no usan la fecha programada como
sustituto. Muestran «Fecha de ejecución pendiente». Para crear los seguimientos
históricos faltantes, después de migrar, ejecutar `python -m app.cli sync-reports
--actor <usuario con report.manage>` dentro del contenedor API. El comando no
modifica fechas ni contenido operativo y solo imprime agregados.

## Calidad

El revisor registra trece criterios: empresa, NIT, OPS, ortografía, paginación y
tabla de contenido, serial de equipo, ejecutiva EIS, puntos, resultados, análisis,
títulos, certificado vigente y licencia de salud ocupacional. Los hallazgos de
calidad del registro importado también se consultan en esta ficha.

La revisión es manual y documental. El revisor comprueba los trece criterios sin
transcribir otra vez los datos de referencia de la actividad. Puede cambiar todos
los resultados y observaciones antes de pulsar «Guardar cambios» al final. El
servidor guarda el conjunto en una sola transacción con control de versión.
Los KPI muestran pendientes, conformes y no conformes mientras se edita, además
de los criterios no aplicables cuando existan. Las filas editadas se resaltan en
verde y distinguen cambios sin guardar de revisiones ya guardadas.
Los controles de equipo pueden justificarse como no aplicables; OPS solo si la
actividad no tiene OPS. Los demás criterios son obligatorios.

No conforme y No aplica exigen explicación. Aprobar exige todos los criterios
conformes o una excepción aplicable justificada. Cambiar datos auditados, ejecución,
profesional o PDF reinicia la revisión y conserva los resultados previos en la
auditoría. La entrega y las tres aprobaciones de facturación permanecen separadas.
Si se corrige la ejecución a cero puntos, el seguimiento sale de la operación y
la entrega se revoca con auditoría. Una ejecución posterior reutiliza el mismo
informe, conserva los documentos y exige registrar su nueva entrega.

## API

Todas las rutas tienen prefijo `/api/v1`, `project_id` y permisos por proyecto.

| Ruta | Permiso | Uso |
| --- | --- | --- |
| GET /reports | report.read | Búsqueda, estado, alerta, paginación y resumen |
| GET /reports/summary | report.read | Contadores de entrega y calidad |
| GET /reports/{id} | report.read | Detalle, referencias, criterios, documentos e historial |
| PATCH /reports/{id} | report.manage | Fecha real, equipo, datos transcritos y observaciones |
| POST /reports/{id}/delivery | report.manage | Fecha y soporte de entrega |
| POST /reports/{id}/documents | report.manage | Nueva versión PDF mediante multipart |
| GET /reports/{id}/documents/{attachment_id} | report.read | Descarga autenticada |
| PATCH /reports/{id}/checks/{code} | report.review | Criterio y evidencia |
| PATCH /reports/{id}/checks | report.review | Guardado conjunto de criterios, conclusión y resultado |
| POST /reports/{id}/review | report.review | Aprobar o solicitar correcciones |

Las escrituras requieren `expected_version`. Una versión obsoleta devuelve 409.
El guardado conjunto acepta `expected_quality_version` para detectar cambios de
otros revisores sin que una corrección de entrega bloquee o sobrescriba la auditoría.
Un envío conjunto inválido no guarda ninguno de sus cambios. «Aprobar calidad»
exige todos los criterios resueltos; se puede guardar un avance con pendientes.
El formulario de referencia se retiró de la interfaz. Los datos históricos se
conservan, junto con las rutas anteriores para compatibilidad.
El proyecto, la relación del documento y las capacidades se verifican en servidor.
La eliminación lógica de una actividad retira su informe de la operación, sin
eliminar filas, documentos ni auditoría.

## Búsqueda y soportes

Los códigos y filtros de selección permiten escribir texto o números parciales,
sin distinguir tildes o mayúsculas. Se elige un resultado de la lista; los valores
de código y las relaciones almacenadas siguen siendo los mismos.

Las fichas de actividad, asesor e informe muestran «Vista previa» y «Descargar».
Los archivos se solicitan con autorización por usuario y proyecto, sin incluir
credenciales en las URL. La vista previa muestra PDF, imágenes y texto. Los soportes
DOCX, XLSX y PPTX tienen una vista de texto o valores limitada; el original siempre
se conserva para descargar y revisar su formato completo. Otros formatos se abren
mediante descarga en su aplicación original.
