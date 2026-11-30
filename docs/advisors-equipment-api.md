# Contrato backend: equipo asesor e inventario

Todas las rutas usan el prefijo `/api/v1`, autenticación Bearer y el parámetro
`project_id`. Los permisos son `advisor.read`, `advisor.manage`, `equipment.read` y
`equipment.manage`, según la operación. Los errores conservan el sobre
`{"error":{"code", "message", "details", "request_id"}}`.

## Equipo asesor

### Listar

`GET /advisors`

Parámetros: `project_id`, `search` (nombre o documento), `is_available`,
`include_inactive`, `limit` (1–100) y `offset`. La respuesta sigue siendo una lista para
compatibilidad; el total anterior a la paginación se entrega en `X-Total-Count`. Consultar
inactivos requiere `advisor.manage`.

### Registrar

`POST /advisors`

```json
{
  "full_name": "Asesora Sintética",
  "document_number": "001234-A",
  "email": "asesora@example.test",
  "city": "Bogotá",
  "license_number": "LIC-SYNTHETIC-1",
  "license_expires_on": "2027-12-31",
  "competencies": ["Higiene industrial"]
}
```

`document_number` se guarda como texto y es obligatorio para altas nuevas. Su unicidad,
igual que la del correo, se limita al proyecto. Los registros heredados sin documento no
se fabrican ni se eliminan: la migración deja el campo nullable para poder remediarlos.

### Ficha y edición parcial

- `GET /advisors/{advisor_id}` devuelve la ficha, los documentos vigentes y los tipos
  presentes/ausentes.
- `PATCH /advisors/{advisor_id}` edita únicamente campos enviados. Requiere
  `expected_version`; un campo omitido se conserva y `null` solo limpia ciudad, licencia o
  fecha de vencimiento.

```json
{
  "city": "Medellín",
  "is_available": false,
  "expected_version": 3
}
```

Nombre, documento y correo no admiten `null`. Los conflictos de identificación devuelven
HTTP 409 y `ADVISOR_IDENTITY_CONFLICT`; una versión obsoleta devuelve
`VERSION_CONFLICT`.

### Documentos PDF

Tipos admitidos: `EPS_CERTIFICATE`, `ARL_CERTIFICATE`, `PROFESSIONAL_LICENSE` e
`IDENTITY_DOCUMENT`.

- `GET /advisors/{advisor_id}/documents`: lista vigentes; `include_history=true` incluye
  reemplazados.
- `POST /advisors/{advisor_id}/documents/{document_type}`: carga o reemplaza mediante
  `multipart/form-data`, campo `file`.
- `GET /advisors/{advisor_id}/documents/{document_id}/download`: descarga autenticada.

Ejemplo:

```bash
curl -X POST \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@certificado-sintetico.pdf;type=application/pdf" \
  "http://localhost:8000/api/v1/advisors/ADVISOR_ID/documents/EPS_CERTIFICATE?project_id=PROJECT_ID"
```

Se validan extensión, MIME declarado, tamaño y estructura interna. El límite usa
`MAX_UPLOAD_MB` (20 MB por defecto). El nombre original es solo metadato; la clave interna
se genera en el servidor. El archivo nuevo se valida y guarda antes de cambiar la versión
vigente. Si falla la transacción, el archivo nuevo se compensa y el documento anterior
continúa vigente. No se infiere autenticidad, aprobación ni vigencia del contenido.

No hay una regla aprobada que haga obligatorios los cuatro adjuntos. Por ello, la ficha
informa `present_types` y `missing_types`, sin clasificar arbitrariamente el perfil como
completo o incompleto.

## Inventario de equipos

### Listar y consultar

- `GET /equipment`: acepta `ownership_type`, `responsible_advisor_id`, `owner` heredado,
  `calibration_provider`, `is_active`, `include_inactive`, `calibration_status`,
  `alert_level`, `search`, `limit` y `offset`.
- `GET /equipment/{equipment_id}`: devuelve la ficha individual.
- `GET /equipment/notifications/summary`: conserva el resumen de alertas existente.

La respuesta tipo lista conserva compatibilidad y usa `X-Total-Count`. Filtros y conteo se
aplican antes de paginar. Los inactivos solo se consultan con `equipment.manage`.

`calibration_status` tiene tres valores independientes de `is_active`: `VALID`, `EXPIRED`
y `UNKNOWN`. La fecha de próxima calibración sigue vigente durante todo ese día en
`America/Bogota`; pasa a vencida al día siguiente. `alert_level` conserva las ventanas ya
existentes (`ONE_WEEK`, `ONE_MONTH`, `TWO_MONTHS`) y `warnings` añade código, motivo y
fecha relacionada.

### Edición parcial

`PATCH /equipment/{equipment_id}` requiere `expected_version` y admite identificación
técnica, custodia, responsable, proveedor, servicio, certificado, fechas y actividad.

Custodia con higienista:

```json
{
  "ownership_type": "FREELANCE",
  "responsible_advisor_id": "00000000-0000-0000-0000-000000000001",
  "calibration_provider": "Laboratorio Sintético",
  "expected_version": 2
}
```

Traslado a OCA y cambio de actividad:

```json
{
  "ownership_type": "OCA",
  "is_active": false,
  "expected_version": 3
}
```

`FREELANCE` exige un asesor activo del mismo proyecto. Al pasar a `OCA`, el custodio
actual se limpia; la auditoría conserva el hecho del cambio. Modificar `is_active` no
cambia fechas ni condición de calibración. `calibration_provider` es el campo explícito;
`laboratory` continúa como alias de respuesta temporal para el frontend existente y el
valor original importado no se destruye.

## Migración

La revisión `0006_advisors_equipment` añade documento y versión al asesor, historial de
PDF, custodio relacionado y proveedor explícito. Copia `equipment.laboratory` a
`calibration_provider` porque el importador y el cliente existentes ya documentan ese
campo como proveedor. No asigna documentos ni custodios a datos heredados ambiguos.

Aplicación: `alembic upgrade head`. Reversión de esquema: `alembic downgrade
0005_equipment_catalog`. La reversión elimina el historial nuevo de documentos y, por
tanto, no es una reversión sin pérdida si ya hubo cargas.
