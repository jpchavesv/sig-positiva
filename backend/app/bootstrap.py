from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BusinessRule,
    LegacyStatusMapping,
    Organization,
    Permission,
    Project,
    Role,
    WorkflowStatus,
)
from app.modules.procedure.service import bootstrap_procedure

WORKFLOW_STATUSES = {
    "RECEIVED": "Recibida",
    "VALIDATION_PENDING": "Validación pendiente",
    "READY_TO_ASSIGN": "Lista para asignar",
    "ASSIGNMENT_IN_PROGRESS": "Proceso de asignación",
    "SCHEDULED": "Asignada al higienista",
    "IN_EXECUTION": "En ejecución",
    "EXECUTION_NOVELTY": "Novedad de ejecución",
    "EXECUTED": "Ejecutada",
    "APPROVALS_PENDING": "Firma y aprobaciones pendientes",
    "DELETED": "Eliminada",
    "ACTA_PENDING": "Pendiente firma cliente",
    "EIS_APPROVAL_PENDING": "Pendiente aprobación EIS",
    "LAB_APPROVAL_PENDING": "Pendiente aprobación laboratorio",
    "REPORT_PENDING": "Informe pendiente",
    "INTERNAL_REVIEW": "Revisión interna",
    "CORRECTION_PENDING": "Corrección pendiente",
    "EXTERNAL_APPROVAL_PENDING": "Aprobación externa pendiente",
    "READY_TO_BILL": "Lista para facturar",
    "BILLED": "Facturada",
    "CLOSED": "Cerrada",
    "CANCELLATION_IN_PROGRESS": "Cancelación en proceso",
    "CANCELLED": "Cancelada",
    "POINTS_RELEASE_PENDING": "Liberación de puntos pendiente",
    "POINTS_RELEASED": "Puntos liberados",
    "ALISSTA_ADJUSTMENT_PENDING": "Ajuste ALISSTA pendiente",
}

PERMISSIONS = {
    "report.read": "Consultar seguimiento de informes",
    "report.manage": "Registrar informes y entregas",
    "report.review": "Auditar calidad de informes",
    "dashboard.read": "Consultar dashboard",
    "activity.read": "Consultar actividades",
    "activity.create": "Crear actividades nativas",
    "activity.manage": "Editar datos operativos de actividades",
    "activity.delete": "Eliminar actividades conservando su historial",
    "activity.transition": "Cambiar estado de actividades",
    "procedure.read": "Consultar el procedimiento de una actividad",
    "procedure.manage": "Gestionar tareas y criterios del procedimiento",
    "advisor.read": "Consultar asesores",
    "advisor.manage": "Administrar asesores",
    "equipment.read": "Consultar equipos y alertas de calibración",
    "equipment.manage": "Administrar la base de equipos",
    "assignment.manage": "Asignar y programar actividades",
    "catalog.read": "Consultar catálogo y reglas",
    "catalog.manage": "Administrar catálogo y reglas",
}

ROLE_PERMISSIONS = {
    "ADMIN": set(PERMISSIONS),
    "PROJECT_DIRECTION": set(PERMISSIONS),
    "PROGRAMMER": {
        "report.read", "report.manage",
        "dashboard.read",
        "activity.read",
        "activity.create",
        "activity.manage",
        "activity.transition",
        "procedure.read",
        "procedure.manage",
        "advisor.read",
        "advisor.manage",
        "equipment.read",
        "equipment.manage",
        "assignment.manage",
        "catalog.read",
    },
    "TECH_REVIEWER": {
        "report.read", "report.manage", "report.review",
        "dashboard.read",
        "activity.read",
        "activity.transition",
        "procedure.read",
        "procedure.manage",
        "advisor.read",
        "equipment.read",
        "catalog.read",
    },
    "ADVISOR": {
        "report.read", "report.manage",
        "dashboard.read",
        "activity.read",
        "activity.transition",
        "procedure.read",
        "procedure.manage",
        "equipment.read",
    },
    "LOGISTICS": {
        "dashboard.read",
        "activity.read",
        "procedure.read",
        "procedure.manage",
        "equipment.read",
    },
    "BILLING": {
        "report.read",
        "dashboard.read",
        "activity.read",
        "activity.transition",
        "procedure.read",
        "procedure.manage",
    },
    "AUDITOR": {
        "report.read",
        "dashboard.read",
        "activity.read",
        "procedure.read",
        "catalog.read",
        "equipment.read",
    },
}

ROLE_NAMES = {
    "ADMIN": "Administrador",
    "PROJECT_DIRECTION": "Dirección de proyecto",
    "PROGRAMMER": "Programador",
    "TECH_REVIEWER": "Revisor técnico",
    "ADVISOR": "Asesor / higienista",
    "LOGISTICS": "Logística",
    "BILLING": "Facturación",
    "AUDITOR": "Auditor",
}

INITIAL_STATUS_MAPPINGS = (
    ("PROCESO DE ASIGNACION", "ASSIGNMENT_IN_PROGRESS", "assignment_status", "IN_PROGRESS"),
    ("PROGRAMADA", "SCHEDULED", "assignment_status", "SCHEDULED"),
    ("PENDIENTE CARGUE HIGIENISTA", "REPORT_PENDING", "report_status", "PENDING_ADVISOR"),
    ("LIBERAR PUNTOS", "POINTS_RELEASE_PENDING", "closure_status", "POINTS_PENDING"),
    ("PUNTOS LIBERADOS", "POINTS_RELEASED", "closure_status", "POINTS_RELEASED"),
    ("GESTION DE CANCELACION", "CANCELLATION_IN_PROGRESS", "closure_status", "CANCELLING"),
    ("CANCELADA", "CANCELLED", "closure_status", "CANCELLED"),
    ("AJUSTES ALISSTA", "ALISSTA_ADJUSTMENT_PENDING", "validation_status", "ALISSTA_PENDING"),
    ("PENDIENTE FIRMA CLIENTE", "ACTA_PENDING", "act_status", "PENDING_CLIENT_SIGNATURE"),
    ("OBSERVACIONES CLIENTE", "CORRECTION_PENDING", "report_status", "CUSTOMER_COMMENTS"),
    (
        "PENDIENTE APROBACION EIS",
        "EXTERNAL_APPROVAL_PENDING",
        "approval_status",
        "PENDING_EIS",
    ),
    ("OBSERVACIONES EIS", "CORRECTION_PENDING", "report_status", "EIS_COMMENTS"),
    (
        "PENDIENTE APROBACION LABORATORIO",
        "EXTERNAL_APPROVAL_PENDING",
        "approval_status",
        "PENDING_LAB",
    ),
    ("OBSERVACIONES LABORATORIO", "CORRECTION_PENDING", "report_status", "LAB_COMMENTS"),
    ("PENDIENTE REPORTE LABORATORIO", "REPORT_PENDING", "report_status", "PENDING_LAB"),
    ("NOVEDAD ACTA", "EXECUTION_NOVELTY", "act_status", "NOVELTY"),
    ("REGISTRAR APP", "VALIDATION_PENDING", "validation_status", "PENDING_APP_REGISTRATION"),
)

PENDING_RULES = (
    (
        "COMMISSION_ACCEPTANCE_LIMIT",
        "Tiempo máximo de aceptación de comisión",
        "30",
        "MINUTES",
        "CALENDAR",
    ),
    ("INITIAL_REPORT_DELIVERY", "Entrega inicial de informe", "5", "DAYS", "CALENDAR"),
    ("REPORT_CORRECTION_LIMIT", "Corrección de informe", "24", "HOURS", "CALENDAR"),
    (
        "REPORT_CORRECTION_OWNER",
        "Responsable de la corrección",
        "Higienista ajusta; OCA valida",
        "TEXT",
        None,
    ),
    (
        "HEADQUARTERS_FINAL_APPROVAL",
        "Aprobación final de Casa Matriz",
        "Después de cliente/EIS",
        "MILESTONE",
        None,
    ),
    ("OVERDUE_ASSIGNMENT_BLOCK", "Bloqueo por mora", "Más de 3 mediciones", "CONDITION", None),
    ("SAMPLES_EQUIPMENT_RETURN", "Retorno de muestras y equipos", "24", "HOURS", "CALENDAR"),
    ("OFFICIAL_TECHNICAL_MINIMUMS", "Matriz oficial de mínimos", None, "VERSIONED_CATALOG", None),
)


def bootstrap_master_data(db: Session) -> tuple[Organization, Project, Role]:
    for code, label in WORKFLOW_STATUSES.items():
        workflow_status = db.get(WorkflowStatus, code)
        if workflow_status is None:
            db.add(
                WorkflowStatus(
                    code=code, label=label,
                    is_terminal=code in {"CLOSED", "POINTS_RELEASED", "DELETED"}
                )
            )
        else:
            workflow_status.label = label
    permission_models: dict[str, Permission] = {}
    for code, description in PERMISSIONS.items():
        model = db.scalar(select(Permission).where(Permission.code == code))
        if model is None:
            model = Permission(code=code, description=description)
            db.add(model)
        permission_models[code] = model
    roles: dict[str, Role] = {}
    for role_code, permission_codes in ROLE_PERMISSIONS.items():
        role = db.scalar(select(Role).where(Role.code == role_code))
        if role is None:
            role = Role(code=role_code, name=ROLE_NAMES[role_code])
            db.add(role)
        role.permissions = [permission_models[code] for code in sorted(permission_codes)]
        roles[role_code] = role
    organization = db.scalar(select(Organization).where(Organization.name == "OCA"))
    if organization is None:
        organization = Organization(name="OCA")
        db.add(organization)
        db.flush()
    project = db.scalar(
        select(Project).where(
            Project.organization_id == organization.id, Project.code == "POSITIVA"
        )
    )
    if project is None:
        project = Project(
            organization_id=organization.id, code="POSITIVA", name="Contrato Positiva"
        )
        db.add(project)
        db.flush()
    for legacy_value, stage, substatus_field, substatus_value in INITIAL_STATUS_MAPPINGS:
        mapping_exists = db.scalar(
            select(LegacyStatusMapping).where(
                LegacyStatusMapping.project_id == project.id,
                LegacyStatusMapping.legacy_value == legacy_value,
            )
        )
        if mapping_exists is None:
            db.add(
                LegacyStatusMapping(
                    project_id=project.id,
                    legacy_value=legacy_value,
                    workflow_stage=stage,
                    substatus_field=substatus_field,
                    substatus_value=substatus_value,
                    is_active=True,
                )
            )
    for key, description, value, unit, calendar in PENDING_RULES:
        rule_exists = db.scalar(
            select(BusinessRule).where(
                BusinessRule.project_id == project.id,
                BusinessRule.key == key,
                BusinessRule.version == 1,
            )
        )
        if rule_exists is None:
            db.add(
                BusinessRule(
                    project_id=project.id,
                    key=key,
                    description=description,
                    proposed_value=value,
                    unit=unit,
                    calendar_type=calendar,
                    status="PENDING_VALIDATION",
                    version=1,
                    is_active=False,
                    source="Procedimiento Positiva / decisión por validar",
                )
            )
    db.commit()
    bootstrap_procedure(db, project.id)
    return organization, project, roles["ADMIN"]
