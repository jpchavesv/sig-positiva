# Catálogo de actividades

La administración muestra únicamente el catálogo, con búsqueda por código o
descripción y filtro de habilitación. Las reglas de negocio no se consultan ni
se muestran en esta pantalla; sus registros y configuración se conservan.

Con `catalog.manage` se pueden agregar o editar código, descripción, mínimo
operativo y mínimo técnico, y habilitar o deshabilitar actividades. Ambos mínimos
son valores independientes, positivos, con hasta dos decimales; pueden quedar sin
definir. Los usuarios con `catalog.read` tienen consulta sin controles de edición.

Las deshabilitadas se conservan en el catálogo administrativo y se retiran de la
selección para nuevos registros. El servidor rechaza su uso en nuevas actividades.
Editar el catálogo no reescribe los códigos, descripciones o puntos históricos
de las actividades ya guardadas, ni aprueba automáticamente reglas pendientes.

Las rutas requieren proyecto y capacidad:

| Ruta bajo /api/v1 | Permiso | Uso |
| --- | --- | --- |
| GET /catalog/activities | catalog.read | Códigos habilitados para selección |
| GET /catalog/activities?include_inactive=true | catalog.read | Catálogo administrativo completo |
| POST /catalog/activities | catalog.manage | Crear una actividad del catálogo |
| PATCH /catalog/activities/{id} | catalog.manage | Editar datos, mínimos o habilitación |

La edición exige `expected_version`; una ficha obsoleta devuelve 409. Los códigos
se normalizan en mayúsculas y no se pueden duplicar dentro del proyecto. Las altas
y ediciones agregan auditoría con los valores anteriores y nuevos, sin borrar
registros ni modificar el historial previo.
