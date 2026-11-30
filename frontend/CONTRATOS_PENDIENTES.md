# Contratos pendientes para Equipo asesor e Inventario

La interfaz no simula operaciones que el servidor todavía no ofrece. Para habilitar los controles actualmente marcados como no disponibles se requieren contratos versionados bajo `/api/v1` con permisos por proyecto.

## Equipo asesor

- `POST /advisors`: debe aceptar y devolver `document_number` como texto obligatorio, además de los campos actuales. La unicidad y normalización deben resolverse en el servidor.
- `PATCH /advisors/{advisor_id}`: debe aceptar actualizaciones parciales, devolver el asesor persistido y aplicar control de concurrencia si corresponde.
- Adjuntos por asesor: listar, cargar, descargar y reemplazar por tipo (`EPS_CERTIFICATE`, `ARL_CERTIFICATE`, `PROFESSIONAL_LICENSE`, `IDENTITY_DOCUMENT`). La carga debe aceptar PDF, aplicar el límite configurado y devolver identificador, nombre, tamaño, estado y fecha. Un reemplazo fallido debe conservar el archivo anterior.
- La respuesta de consulta debe exponer número de documento, profesión o especialidad y teléfono solo cuando el modelo real los incorpore.

## Inventario de equipos

- `PATCH /equipment/{equipment_id}`: debe aceptar los campos técnicos, custodia, responsable, proveedor, servicio, certificado y fechas que el modelo autorice; debe devolver el equipo persistido y su versión.
- Cambio de estado: debe persistir `is_active` independientemente del estado calculado de calibración y devolver ambos valores. La calibración vencida no debe reemplazar el estado operativo.
- La consulta debe permitir incluir inactivos cuando el usuario tenga permiso de gestión; el listado actual devuelve únicamente equipos activos.

Hasta que existan estos contratos, la consulta, búsqueda, filtros, paginación y paneles de detalle funcionan con los endpoints disponibles; registro completo de asesores, adjuntos y edición permanecen bloqueados de forma explícita.
