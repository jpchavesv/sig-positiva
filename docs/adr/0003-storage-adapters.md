# ADR 0003: almacenamiento por adaptadores

Estado: aceptado.

`DocumentStorage` define guardar, abrir y verificar archivos por clave. Desarrollo usa un volumen local fuera de Git y guarda hash/metadatos en PostgreSQL. El contrato permite incorporar S3/MinIO sin cambiar los casos de uso. Los nombres suministrados por usuarios nunca determinan por sí solos una ruta física.

