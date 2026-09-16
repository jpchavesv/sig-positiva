from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProcedurePhaseSeed:
    code: str
    name: str
    responsible_role: str
    acceptance_criteria: str
    actions: tuple[tuple[str, str], ...]


PROCEDURE_VERSION = 1
PROCEDURE_SOURCE = "Procedimiento Positiva v1 internalizado en SIG"


PHASES: tuple[ProcedurePhaseSeed, ...] = (
    ProcedurePhaseSeed(
        "RECEPTION_VALIDATION",
        "Recepción y validación",
        "PROGRAMMER",
        "Datos completos, cantidades conciliadas y novedades resueltas antes de programar.",
        (
            ("1", "Identificar una nueva autorización en el SIG"),
            ("2", "Identificar la autorización"),
            ("3", "Archivar la orden de servicio"),
            ("4", "Revisar datos generales"),
            ("5", "Revisar cada actividad"),
            ("6", "Revisar datos de la empresa"),
            ("7", "Revisar contactos"),
            ("8", "Revisar observaciones"),
            ("9", "Validar la información"),
            ("10", "Validar mínimos técnicos autorizados"),
            ("11", "Validar muestreo, análisis y blanco en agentes químicos"),
            ("12", "Gestionar inconsistencias de la orden"),
        ),
    ),
    ProcedurePhaseSeed(
        "INTERNAL_RECORDS",
        "Registro en el SIG",
        "PROGRAMMER",
        "Una actividad por registro y correspondencia exacta con la autorización u OPS.",
        (
            ("13", "Registrar autorización"),
            ("14", "Validar cantidad"),
            ("15", "Crear registro por actividad"),
            ("17", "Registrar número de registro"),
            ("18", "Registrar OPS"),
            ("19", "Registrar número de actividad"),
            ("20", "Registrar fecha de autorización"),
            ("21A", "Registrar sucursal"),
            ("21B", "Registrar ID de actividad"),
            ("23A", "Registrar estado de la orden"),
            ("22", "Registrar NIT"),
            ("23B", "Registrar razón social"),
            ("24A", "Registrar ubicación de la empresa"),
            ("24B", "Registrar ubicación del EIS"),
            ("25", "Registrar actividad autorizada"),
            ("27", "Registrar cantidad o puntos"),
            ("28", "Registrar contacto"),
            ("29", "Registrar observaciones"),
        ),
    ),
    ProcedurePhaseSeed(
        "ADVISOR_SELECTION",
        "Selección del asesor",
        "PROGRAMMER",
        "Competencia, ubicación, disponibilidad y recursos compatibles con la actividad.",
        (
            ("30", "Analizar tipo de actividad"),
            ("31", "Revisar ubicación"),
            ("32", "Revisar disponibilidad"),
            ("33", "Verificar capacidad técnica"),
            ("34", "Verificar licencia y competencia documental"),
            ("35", "Aplicar control de mora y bloqueo operativo"),
            ("36", "Validar equipos"),
            ("37", "Verificar calibración y mantenimiento de equipos"),
            ("38", "Validar insumos"),
            ("39", "Definir asesor"),
        ),
    ),
    ProcedurePhaseSeed(
        "SCHEDULING_ASSIGNMENT",
        "Programación y asignación",
        "PROGRAMMER",
        "Asignación aceptada y programación coherente entre empresa, asesor y SIG.",
        (
            ("40", "Planear duración y ruta de la comisión"),
            ("41", "Contactar al asesor"),
            ("42", "Confirmar aceptación"),
            ("43", "Registrar asesor"),
            ("44A", "Registrar ID de actividad para la asignación"),
            ("44B", "Registrar fecha"),
            ("46", "Actualizar clasificación interna"),
            ("47", "Registrar horario"),
            ("48", "Registrar EIS"),
            ("49", "Entregar información completa al asesor"),
            ("50", "Confirmar recepción de la información"),
            ("51", "Confirmar programación con la empresa"),
            ("52", "Formalizar la asignación en el SIG"),
        ),
    ),
    ProcedurePhaseSeed(
        "PRE_FOLLOW_UP",
        "Seguimiento previo",
        "PROGRAMMER",
        "Acceso, horario, personal, equipos e insumos reconfirmados antes de ejecutar.",
        (
            ("53", "Revisar actividades próximas"),
            ("56", "Gestionar novedades previas"),
            ("57", "Realizar alistamiento técnico y logístico"),
        ),
    ),
    ProcedurePhaseSeed(
        "EXECUTION",
        "Ejecución",
        "ADVISOR",
        "Alcance autorizado respetado y evidencias técnicas y acta completas.",
        (
            ("58", "Ejecutar actividad"),
            ("59", "Gestionar anomalías en planta"),
            ("60", "Controlar discrepancias frente a la orden"),
            ("61", "Informar ejecución"),
            ("62", "Registrar novedad"),
            ("63", "Reprogramar cuando corresponda"),
            ("65", "Registrar la orden de servicio y su acta en el SIG"),
            ("66", "Realizar seguimiento a la firma del cliente"),
            ("67", "Retornar muestras, blancos y equipos"),
        ),
    ),
    ProcedurePhaseSeed(
        "REPORT_UPLOAD",
        "Informe y cargue",
        "TECH_REVIEWER",
        "Informe completo, trazable, legible y correspondiente a la actividad ejecutada.",
        (
            ("68", "Definir fecha estimada de cargue"),
            ("69", "Hacer seguimiento al informe"),
            ("70", "Recibir informe"),
            ("71", "Registrar recepción o cargue"),
            ("72", "Realizar revisión técnica y documental del informe"),
            ("73", "Gestionar correcciones internas del informe"),
            ("74", "Archivar las versiones revisadas"),
            ("75", "Registrar entrega del informe a la empresa y al EIS"),
            ("76", "Publicar el informe final dentro del SIG"),
            ("77", "Controlar oportunidad"),
            ("78", "Gestionar informe pendiente"),
        ),
    ),
    ProcedurePhaseSeed(
        "APPROVAL",
        "Aprobación",
        "TECH_REVIEWER",
        "Sin observaciones abiertas y con evidencia de aprobación disponible.",
        (
            ("79", "Verificar estado del informe"),
            ("80", "Revisar observaciones"),
            ("81", "Solicitar corrección"),
            ("82", "Hacer seguimiento a la corrección"),
            ("83", "Confirmar aprobación"),
            ("84", "Gestionar aprobación final de Casa Matriz"),
            ("85", "Registrar aprobación del EIS"),
            ("86", "Controlar tiempo de aprobación del EIS"),
        ),
    ),
    ProcedurePhaseSeed(
        "STATUS_CONTROL",
        "Estado",
        "PROGRAMMER",
        "El estado coincide con los soportes y con la situación real de la actividad.",
        (("87", "Actualizar estado"), ("88", "Registrar cancelación")),
    ),
    ProcedurePhaseSeed(
        "PAYABLES",
        "Cuentas de cobro",
        "BILLING",
        "Coherencia entre actividad, proveedor, soportes, valores y estado.",
        (
            ("90", "Identificar servicio ejecutado"),
            ("91", "Registrar cuenta de cobro"),
            ("92", "Registrar fecha de factura del proveedor"),
            ("93", "Registrar orden de compra"),
            ("94", "Consolidar costos"),
        ),
    ),
    ProcedurePhaseSeed(
        "CUSTOMER_BILLING",
        "Facturación Positiva",
        "BILLING",
        "Actividad aprobada, soportada y relacionada con la facturación al cliente.",
        (
            ("95", "Validar actividad para facturación"),
            ("96", "Asociar factura Positiva"),
            ("97", "Actualizar control de facturación"),
        ),
    ),
    ProcedurePhaseSeed(
        "CLOSURE",
        "Cierre",
        "BILLING",
        "Trazabilidad integral completa y estado final coherente con los soportes.",
        (
            ("98", "Validar autorización"),
            ("102", "Actualizar estado final"),
            ("103", "Realizar verificación final"),
        ),
    ),
)


CLOSURE_CRITERIA: tuple[tuple[str, str, str, str], ...] = (
    (
        "Autorización identificada",
        "Asociación con autorización, OPS y número de actividad.",
        "Orden registrada en el SIG.",
        "PROGRAMMER",
    ),
    (
        "Validación técnica previa",
        "Mínimos técnicos y controles químicos validados.",
        "Validación o novedad cerrada.",
        "TECH_REVIEWER",
    ),
    (
        "Registro completo",
        "Información obligatoria completa y actualizada.",
        "Registro nativo de la actividad.",
        "PROGRAMMER",
    ),
    (
        "Asesor identificado",
        "Profesional competente, habilitado y asignado.",
        "Perfil, licencia y aceptación.",
        "PROGRAMMER",
    ),
    (
        "Equipos e insumos controlados",
        "Recursos disponibles y vigentes.",
        "Relación de equipos y certificados.",
        "LOGISTICS",
    ),
    (
        "Programación definida",
        "Fecha, horario, empresa, asesor y ruta confirmados.",
        "Programación registrada.",
        "PROGRAMMER",
    ),
    (
        "Ejecución gestionada",
        "Ejecución conforme o novedad formal cerrada.",
        "Evidencias técnicas.",
        "ADVISOR",
    ),
    (
        "Acta controlada",
        "Acta completa, firmada, legible y asociada.",
        "Acta digital registrada.",
        "PROGRAMMER",
    ),
    (
        "Muestras y equipos retornados",
        "Cadena de custodia y devoluciones cerradas cuando aplican.",
        "Soporte de devolución.",
        "LOGISTICS",
    ),
    (
        "Informe controlado",
        "Informe recibido, revisado, corregido, archivado y publicado.",
        "Versión final y revisión.",
        "TECH_REVIEWER",
    ),
    (
        "Observaciones atendidas",
        "No existen ajustes pendientes.",
        "Registro de observaciones cerrado.",
        "TECH_REVIEWER",
    ),
    (
        "Aprobación EIS controlada",
        "Visto bueno registrado cuando aplica.",
        "Evidencia de aprobación.",
        "PROGRAMMER",
    ),
    (
        "Aprobación Casa Matriz",
        "Aprobación final registrada cuando la regla aplique.",
        "Evidencia o no aplicabilidad justificada.",
        "PROJECT_DIRECTION",
    ),
    (
        "Información administrativa",
        "Cuentas, facturas, costos y órdenes gestionados.",
        "Registros financieros internos.",
        "BILLING",
    ),
    (
        "Facturación",
        "Facturación a Positiva registrada cuando corresponde.",
        "Factura y control financiero.",
        "BILLING",
    ),
    (
        "Estado final actualizado",
        "Situación definitiva consistente con soportes.",
        "Estado final y auditoría.",
        "BILLING",
    ),
)


CRITICAL_EVIDENCE_TERMS = (
    "archivar",
    "mínimos",
    "licencia",
    "calibración",
    "aceptación",
    "confirmar programación",
    "ejecutar",
    "anomalías",
    "firma",
    "retornar",
    "recibir informe",
    "revisión técnica",
    "correcciones",
    "publicar",
    "aprobación",
    "cancelación",
    "cuenta de cobro",
    "factura",
    "orden de compra",
    "facturación",
    "verificación final",
)


def requires_evidence(action: str) -> bool:
    lowered = action.casefold()
    return any(term in lowered for term in CRITICAL_EVIDENCE_TERMS)


def total_steps() -> int:
    return sum(len(phase.actions) for phase in PHASES)
