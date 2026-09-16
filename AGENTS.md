# Convenciones para agentes

## Alcance

- Este repositorio implementa SIG Positiva como monolito modular: FastAPI y PostgreSQL en `backend/`, React en `frontend/`.
- La interfaz y los mensajes funcionales se escriben en español. Los identificadores internos se escriben en inglés.
- PostgreSQL es la única base principal y de integración. No se sustituye por SQLite.

## Datos y seguridad

- Nunca incorporar libros Excel reales, cargas, NIT, nombres, teléfonos, correos, tarifas reales, secretos ni archivos del volumen `storage/` al historial de Git.
- Los fixtures y semillas deben ser sintéticos. Cualquier salida de diagnóstico debe limitarse a estructura y agregados no identificables.
- Los cambios operativos se anulan o marcan mediante estado; la interfaz normal no borra físicamente registros.
- El historial de estado y la auditoría son append-only.

## Verificación

- Backend: `ruff check app tests`, `mypy app`, `pytest` y pruebas de integración contra PostgreSQL.
- Frontend: `pnpm run lint`, `pnpm test`, `pnpm run build`.
- Entorno: `docker compose config`; para el flujo completo, `docker compose up --build` y `npm run test:e2e`.
- No declarar una prueba como ejecutada si Docker, PostgreSQL u otra dependencia no están disponibles.

## Diseño

- Las reglas pendientes permanecen inactivas hasta aprobación administrativa.
- Fechas funcionales usan `America/Bogota`; timestamps persistidos usan UTC.
- Dinero se modela con `Decimal`/`NUMERIC`; identificadores externos siempre son texto.
- Las rutas HTTP nuevas se versionan bajo `/api/v1` y usan permisos por capacidad y proyecto.
