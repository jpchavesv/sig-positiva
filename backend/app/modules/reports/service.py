from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import clock
from app.core.errors import AppError
from app.models import (
    ActivityReport,
    AuditEvent,
    ReportAuditCheck,
    ServiceActivity,
    User,
)
from app.modules.reports.schemas import ReportItem

# These are documentary checks performed by the reviewer, not automatic PDF analysis.
AUDIT_CRITERIA = {
    "COMPANY_NAME": (
        "Razón social o nombre de empresa",
        "Debe coincidir con la empresa de la actividad.",
    ),
    "TAX_ID": (
        "NIT",
        "Debe coincidir con el NIT de la actividad; conserve dígitos y verificadores.",
    ),
    "OPS": ("OPS", "Debe coincidir con la OPS de la actividad."),
    "SPELLING": ("Ortografía", "Revise ortografía y redacción de todo el informe."),
    "TABLE_OF_CONTENTS": (
        "Páginas y tabla de contenido",
        "Verifique numeración y correspondencia de cada sección.",
    ),
    "EQUIPMENT_SERIAL": (
        "Serial del equipo",
        "Compare metodología, certificado incluido e inventario del equipo usado.",
    ),
    "ASSIGNING_EXECUTIVE": (
        "Ejecutiva que asigna la actividad",
        "Compare el nombre de la ejecutiva EIS registrado en la actividad.",
    ),
    "POINTS_RESULTS": (
        "Cantidad de puntos",
        "Los puntos del informe y de la tabla de resultados deben coincidir con los ejecutados.",
    ),
    "RESULTS_VALIDATION": (
        "Validación de resultados",
        "Revise valores, unidades, cálculos y coherencia de resultados.",
    ),
    "ANALYSIS_VALIDATION": (
        "Validación del análisis",
        "Revise interpretación, conclusiones y correspondencia con los resultados.",
    ),
    "SECTION_HEADINGS": (
        "Títulos de las secciones",
        "Verifique títulos en metodología, resultados, análisis y demás secciones.",
    ),
    "CALIBRATION_VALIDITY": (
        "Vigencia del certificado del equipo",
        "El certificado debe estar vigente en la fecha real de ejecución.",
    ),
    "OCCUPATIONAL_LICENSE": (
        "Licencia de salud ocupacional",
        "Revise la licencia del profesional y su vigencia documental.",
    ),
}
OPTIONAL_CHECKS = {"EQUIPMENT_SERIAL", "CALIBRATION_VALIDITY", "OPS"}


def audit(
    db: Session,
    report: ActivityReport,
    user: User,
    action: str,
    reason: str,
    changes: dict[str, object],
    request_id: str | None = None,
) -> None:
    db.add(
        AuditEvent(
            project_id=report.project_id,
            user_id=user.id,
            entity_type="activity_report",
            entity_id=report.id,
            action=action,
            reason=reason,
            changes=changes,
            request_id=request_id,
        )
    )


def ensure_report(
    db: Session, activity: ServiceActivity, user: User, request_id: str | None = None
) -> ActivityReport | None:
    if not activity.executed_points or activity.executed_points <= 0:
        return None
    with db.no_autoflush:
        report = next(
            (
                item
                for item in db.new
                if isinstance(item, ActivityReport) and item.activity_id == activity.id
            ),
            None,
        )
        if report is None:
            report = db.scalar(
                select(ActivityReport).where(ActivityReport.activity_id == activity.id)
            )
        if report is not None:
            return report
        report = ActivityReport(
            id=uuid.uuid4(),
            project_id=activity.project_id,
            activity_id=activity.id,
            status="PENDING_REVIEW",
            quality_version=1,
            audit_data={},
        )
        report.checks = [ReportAuditCheck(code=code, status="PENDING") for code in AUDIT_CRITERIA]
        db.add(report)
        audit(
            db,
            report,
            user,
            "REPORT_CREATED",
            "Seguimiento creado por ejecución de la actividad",
            {"execution_date_known": activity.executed_on is not None},
            request_id,
        )
        return report


def reset_quality(
    db: Session, report: ActivityReport, user: User, reason: str, request_id: str | None = None
) -> None:
    previous = [{"code": c.code, "status": c.status, "note": c.note} for c in report.checks]
    for check in report.checks:
        check.status, check.note, check.checked_at, check.checked_by_id = (
            "PENDING",
            None,
            None,
            None,
        )
    report.reviewed_at, report.reviewed_by_id = None, None
    report.status = "PENDING_REVIEW"
    report.quality_version = (report.quality_version or 1) + 1
    report.updated_at = clock.now()
    if any(c["status"] != "PENDING" for c in previous):
        audit(
            db,
            report,
            user,
            "REPORT_QUALITY_RESET",
            reason,
            {"previous_checks": previous},
            request_id,
        )


def delivery_alert(
    executed_on: date | None, delivered_on: date | None, today: date
) -> tuple[str, date | None, date | None, int | None]:
    if executed_on is None:
        return "UNKNOWN_EXECUTION_DATE", None, None, None
    warning, due = executed_on + timedelta(days=3), executed_on + timedelta(days=5)
    elapsed = (today - executed_on).days
    if delivered_on:
        alert = "DELIVERED_LATE" if delivered_on > due else "DELIVERED_ON_TIME"
    elif today > due:
        alert = "OVERDUE"
    elif today == due:
        alert = "DUE_TODAY"
    elif today >= warning:
        alert = "WARNING"
    else:
        alert = "ON_TIME"
    return alert, warning, due, elapsed


def item_response(report: ActivityReport, today: date) -> ReportItem:
    activity = report.activity
    alert, warning, due, elapsed = delivery_alert(activity.executed_on, report.delivered_on, today)
    advisor = (
        activity.assignment.advisor.full_name if activity.assignment else activity.advisor_legacy
    )
    return ReportItem(
        id=report.id,
        activity_id=activity.id,
        activity_code=activity.activity_code_snapshot,
        company_name=activity.company.legal_name,
        ops=activity.legacy_ops,
        advisor_name=advisor,
        status=report.status,
        quality_status=report.status,
        quality_version=report.quality_version,
        delivery_status="DELIVERED" if report.delivered_on else "PENDING_DELIVERY",
        executed_on=activity.executed_on,
        warning_on=warning,
        due_on=due,
        delivered_on=report.delivered_on,
        alert=alert,
        days_elapsed=elapsed,
        version=report.version,
    )


def validate_check_note(
    report: ActivityReport, code: str, status: str, note: str | None
) -> str | None:
    normalized = note.strip() if note else None
    normalized = normalized or None
    if status in {"FAIL", "NOT_APPLICABLE"} and not normalized:
        raise AppError(
            "REPORT_CHECK_NOTE_REQUIRED",
            "Explique el hallazgo o por qué no aplica.",
            422,
            {"check": code},
        )
    if status == "NOT_APPLICABLE" and (
        code not in OPTIONAL_CHECKS or (code == "OPS" and report.activity.legacy_ops)
    ):
        raise AppError(
            "REPORT_CHECK_REQUIRED",
            "Este criterio debe validarse y no puede omitirse.",
            422,
            {"check": code},
        )
    return normalized
