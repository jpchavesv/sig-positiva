# ADR 0002: PostgreSQL desde el inicio

Estado: aceptado.

Producción, desarrollo e integración usan PostgreSQL 18. El esquema requiere UUID, JSONB, `NUMERIC`, índices compuestos y transacciones que deben probarse en el mismo motor. SQLite no se usa como sustituto. Las pruebas unitarias de parsers no necesitan base; las pruebas que persisten datos reciben `TEST_DATABASE_URL` de PostgreSQL.

