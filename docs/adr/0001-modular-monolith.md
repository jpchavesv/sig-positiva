# ADR 0001: monolito modular

Estado: aceptado.

SIG Positiva inicia como una API FastAPI y una aplicación React desplegadas junto a PostgreSQL. El backend separa módulos con contratos explícitos, pero comparte proceso y transacción. Esto reduce complejidad operativa mientras el dominio y la carga real se conocen. Los eventos de dominio y el adaptador de almacenamiento dejan puntos de extracción futura sin introducir microservicios, Redis ni colas antes de necesitarlos.

