from __future__ import annotations

import asyncio
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.requests import Request

from app.bootstrap import bootstrap_master_data
from app.core.clock import clock
from app.core.database import Base
from app.core.errors import AppError
from app.models import (
    ActivityAssignment,
    ActivityReport,
    AdvisorProfile,
    Attachment,
    AuditEvent,
    ClientCompany,
    Equipment,
    ProjectMembership,
    Role,
    ServiceActivity,
    User,
)
from app.modules.intake.router import report_execution_points
from app.modules.reports import router as reports
from app.modules.reports.schemas import (
    ReportAuditEntry,
    ReportAuditSave,
    ReportCheckUpdate,
    ReportDelivery,
    ReportReview,
)
from app.modules.reports.service import AUDIT_CRITERIA, delivery_alert, ensure_report
from app.schemas import ExecutionPointsRequest


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (0, "ON_TIME"),
        (2, "ON_TIME"),
        (3, "WARNING"),
        (4, "WARNING"),
        (5, "DUE_TODAY"),
        (6, "OVERDUE"),
        (9, "OVERDUE"),
    ],
)
def test_calendar_alerts_include_weekends(elapsed: int, expected: str) -> None:
    friday = date(2026, 11, 13)
    alert, warning, due, days = delivery_alert(friday, None, friday + timedelta(days=elapsed))
    assert (alert, warning, due, days) == (
        expected,
        date(2026, 11, 16),
        date(2026, 11, 18),
        elapsed,
    )


def test_delivery_stops_overdue_alerts_and_unknown_dates_are_not_invented() -> None:
    executed = date(2026, 11, 1)
    assert delivery_alert(executed, date(2026, 11, 6), date(2026, 12, 1))[0] == "DELIVERED_ON_TIME"
    assert delivery_alert(executed, date(2026, 11, 7), date(2026, 12, 1))[0] == "DELIVERED_LATE"
    assert delivery_alert(None, None, date(2026, 12, 1)) == (
        "UNKNOWN_EXECUTION_DATE",
        None,
        None,
        None,
    )


@pytest.fixture
def context():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL no está configurada")
    engine = create_engine(url)
    assert engine.url.database and engine.url.database.endswith("_test")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _, project, role = bootstrap_master_data(db)
        user = User(
            email="reports-admin@example.test",
            full_name="Revisora Sintética",
            password_hash="unused-test-hash",
        )
        company = ClientCompany(
            project_id=project.id,
            tax_id="SYN-REPORT-001",
            legal_name="Empresa Sintética de Informes",
        )
        advisor = AdvisorProfile(
            project_id=project.id,
            full_name="Profesional Sintético",
            email="reports-advisor@example.test",
            license_number="LIC-SYN-001",
        )
        equipment = Equipment(
            project_id=project.id,
            ownership_type="OCA",
            equipment_name="Equipo sintético",
            serial_number="SER-SYN-001",
            source_sheet="SYNTHETIC",
            source_row=1,
            source_fingerprint="test",
        )
        db.add_all([user, company, advisor, equipment])
        db.flush()
        db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
        activity = ServiceActivity(
            project_id=project.id,
            company_id=company.id,
            workflow_stage="SCHEDULED",
            authorized_points=Decimal("5"),
            legacy_ops="OPS-SYN-001",
            eis_legacy="Ejecutiva Sintética",
        )
        db.add(activity)
        db.flush()
        db.add(
            ActivityAssignment(
                activity_id=activity.id,
                advisor_id=advisor.id,
                assigned_by_id=user.id,
                status="ACCEPTED",
                uses_oca_equipment=True,
                scheduled_start=clock.now(),
                location="Sede sintética",
            )
        )
        db.commit()
        request = Request({"type": "http", "method": "PATCH", "path": "/", "headers": []})
        executed = clock.today() - timedelta(days=5)
        report_execution_points(
            activity.id,
            project.id,
            ExecutionPointsRequest(
                executed_points=5,
                executed_on=executed,
                reason="Ejecución sintética verificada",
                expected_version=activity.version,
            ),
            request,
            db,
            user,
        )
        report = db.scalar(select(ActivityReport))
        assert report
        yield SimpleNamespace(
            db=db,
            project=project,
            user=user,
            advisor=advisor,
            equipment=equipment,
            activity=activity,
            report=report,
            request=request,
            executed=executed,
        )
    Base.metadata.drop_all(engine)
    engine.dispose()


def _deliver(c):
    return reports.register_delivery(
        c.report.id,
        c.project.id,
        ReportDelivery(
            delivered_on=clock.today(),
            reference="Radicado sintético",
            expected_version=c.report.version,
        ),
        c.request,
        c.db,
        c.user,
    )


def _batch(c, statuses=None, **values):
    statuses = statuses or {}
    return ReportAuditSave(
        checks=[
            ReportAuditEntry(
                code=code,
                status=statuses.get(code, "PENDING"),
                note="Hallazgo documental sintético" if statuses.get(code) == "FAIL" else None,
            )
            for code in AUDIT_CRITERIA
        ],
        expected_version=c.report.version,
        **values,
    )


@pytest.mark.integration
def test_report_is_unique_automatic_and_unknown_historical_dates_remain_unknown(context) -> None:
    c = context
    assert c.activity.executed_on == c.executed
    assert ensure_report(c.db, c.activity, c.user).id == c.report.id
    c.db.commit()
    assert c.db.scalar(select(func.count(ActivityReport.id))) == 1
    assert len(c.report.checks) == len(AUDIT_CRITERIA)
    assert reports.reports_summary(c.project.id, c.db, c.user).due_today == 1
    page = reports.list_reports(
        c.project.id, c.db, c.user, search="Sintética", alert="DUE_TODAY", page=1, page_size=20
    )
    assert page.total == 1
    assert page.items[0].activity_id == c.activity.id
    _deliver(c)
    assert reports.reports_summary(c.project.id, c.db, c.user).actionable == 0
    assert (
        reports.list_reports(
            c.project.id, c.db, c.user, alert="DELIVERED_ON_TIME", page=1, page_size=20
        ).total
        == 1
    )
    c.activity.executed_on = None
    c.db.commit()
    assert (
        reports.get_report(c.report.id, c.project.id, c.db, c.user).alert
        == "UNKNOWN_EXECUTION_DATE"
    )
    assert reports.reports_summary(c.project.id, c.db, c.user).unknown_execution_date == 1


@pytest.mark.integration
def test_manual_audit_saves_all_checks_together_without_transcribing_reference_data(
    context,
) -> None:
    c = context
    _deliver(c)
    previous_version = c.report.version
    result = reports.save_audit(
        c.report.id,
        c.project.id,
        _batch(c, {"COMPANY_NAME": "PASS", "EQUIPMENT_SERIAL": "FAIL"}),
        c.request,
        c.db,
        c.user,
    )
    assert result.version == previous_version + 1
    assert sum(check.checked_at is not None for check in result.checks) == 2
    assert c.report.audit_data == {}
    assert c.report.equipment_id is None
    assert (
        c.db.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.action == "REPORT_CHECK_UPDATED")
        )
        == 2
    )
    with pytest.raises(AppError, match="REPORT_AUDIT_INCOMPLETE"):
        reports.review_report(
            c.report.id,
            c.project.id,
            ReportReview(
                status="APPROVED", note="Revisión incompleta", expected_version=c.report.version
            ),
            c.request,
            c.db,
            c.user,
        )
    completed = {code: "PASS" for code in AUDIT_CRITERIA}
    result = reports.save_audit(
        c.report.id,
        c.project.id,
        _batch(c, completed, review_status="APPROVED", review_note="Auditoría documental completa"),
        c.request,
        c.db,
        c.user,
    )
    assert result.status == "APPROVED"
    assert all(check.status == "PASS" and check.checked_at for check in result.checks)
    assert c.report.audit_data == {}
    assert not c.activity.client_signed_at
    report_execution_points(
        c.activity.id,
        c.project.id,
        ExecutionPointsRequest(
            executed_points=4,
            reason="Corrección sintética de ejecución",
            expected_version=c.activity.version,
        ),
        c.request,
        c.db,
        c.user,
    )
    assert c.report.status == "PENDING_REVIEW"
    assert all(check.status == "PENDING" for check in c.report.checks)
    assert (
        c.db.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.action == "REPORT_QUALITY_RESET")
        )
        >= 1
    )


@pytest.mark.integration
def test_bulk_audit_rejection_is_atomic_and_validates_notes_versions_and_permissions(
    context,
) -> None:
    c = context
    _deliver(c)
    previous_version = c.report.version
    entries = _batch(c, {"COMPANY_NAME": "PASS", "SPELLING": "FAIL"})
    entries.checks[3].note = None
    with pytest.raises(AppError, match="REPORT_CHECK_NOTE_REQUIRED"):
        reports.save_audit(c.report.id, c.project.id, entries, c.request, c.db, c.user)
    c.db.commit()
    c.db.expire_all()
    assert c.report.version == previous_version
    assert all(check.status == "PENDING" and check.checked_at is None for check in c.report.checks)
    assert (
        c.db.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.action == "REPORT_CHECK_UPDATED")
        )
        == 0
    )
    duplicate = _batch(c)
    duplicate.checks[-1] = duplicate.checks[0]
    with pytest.raises(AppError, match="INVALID_REPORT_AUDIT"):
        reports.save_audit(c.report.id, c.project.id, duplicate, c.request, c.db, c.user)
    invalid_na = _batch(c)
    invalid_na.checks[1].status = "NOT_APPLICABLE"
    invalid_na.checks[1].note = "No permitido"
    with pytest.raises(AppError, match="REPORT_CHECK_REQUIRED"):
        reports.save_audit(c.report.id, c.project.id, invalid_na, c.request, c.db, c.user)
    with pytest.raises(AppError, match="REPORT_AUDIT_INCOMPLETE"):
        reports.save_audit(
            c.report.id,
            c.project.id,
            _batch(c, review_status="APPROVED", review_note="Todavía faltan criterios"),
            c.request,
            c.db,
            c.user,
        )
    stale = _batch(c)
    stale.expected_version = 1
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        reports.save_audit(c.report.id, c.project.id, stale, c.request, c.db, c.user)
    with pytest.raises(AppError, match="PROJECT_ACCESS_DENIED"):
        reports.save_audit(c.report.id, uuid.uuid4(), _batch(c), c.request, c.db, c.user)


@pytest.mark.integration
def test_report_permissions_versions_documents_and_archive(context, tmp_path, monkeypatch) -> None:
    from io import BytesIO

    c = context
    _deliver(c)
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        reports.register_delivery(
            c.report.id,
            c.project.id,
            ReportDelivery(
                delivered_on=clock.today(), reference="Otra entrega", expected_version=1
            ),
            c.request,
            c.db,
            c.user,
        )
    with pytest.raises(AppError, match="PROJECT_ACCESS_DENIED"):
        reports.get_report(c.report.id, uuid.uuid4(), c.db, c.user)
    billing_role = c.db.scalar(select(Role).where(Role.code == "BILLING"))
    reader = User(
        email="reports-reader@example.test",
        full_name="Lector Sintético",
        password_hash="unused-test-hash",
    )
    c.db.add(reader)
    c.db.flush()
    c.db.add(ProjectMembership(project_id=c.project.id, user_id=reader.id, role_id=billing_role.id))
    c.db.commit()
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        reports.save_audit(c.report.id, c.project.id, _batch(c), c.request, c.db, reader)
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        reports.update_check(
            c.report.id,
            "SPELLING",
            c.project.id,
            ReportCheckUpdate(status="PASS", expected_version=c.report.version),
            c.request,
            c.db,
            reader,
        )
    monkeypatch.setattr(
        reports, "get_settings", lambda: SimpleNamespace(max_upload_mb=1, storage_path=tmp_path)
    )
    for index in range(2):
        reports.update_check(
            c.report.id,
            "SPELLING",
            c.project.id,
            ReportCheckUpdate(status="PASS", expected_version=c.report.version),
            c.request,
            c.db,
            c.user,
        )
        result = asyncio.run(
            reports.upload_report_document(
                c.report.id,
                c.project.id,
                c.request,
                c.db,
                c.user,
                UploadFile(BytesIO(b"%PDF-1.7\nsynthetic"), filename=f"informe-{index}.pdf"),
                c.report.version,
            )
        )
        assert result.checks[3].status == "PENDING"
    assert len(result.attachments) == 2
    document = reports.download_report_document(
        c.report.id, result.attachments[0].id, c.project.id, c.db, reader
    )
    assert document.body.startswith(b"%PDF-")
    assert c.report.delivered_on == clock.today()
    report_execution_points(
        c.activity.id,
        c.project.id,
        ExecutionPointsRequest(
            executed_points=0,
            reason="Corrección: ejecución no realizada",
            expected_version=c.activity.version,
        ),
        c.request,
        c.db,
        c.user,
    )
    assert c.report.delivered_on is None
    assert c.report.status == "PENDING_REVIEW"
    assert (
        c.db.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.action == "REPORT_DELIVERY_REVOKED",
            )
        )
        == 1
    )
    report_execution_points(
        c.activity.id,
        c.project.id,
        ExecutionPointsRequest(
            executed_points=5,
            executed_on=clock.today(),
            reason="Ejecución posterior documentada",
            expected_version=c.activity.version,
        ),
        c.request,
        c.db,
        c.user,
    )
    assert c.db.scalar(select(func.count(ActivityReport.id))) == 1
    assert len(reports.get_report(c.report.id, c.project.id, c.db, c.user).attachments) == 2
    c.activity.workflow_stage = "DELETED"
    c.db.commit()
    assert reports.reports_summary(c.project.id, c.db, c.user).total == 0
    assert c.db.scalar(select(func.count(ActivityReport.id))) == 1
    assert c.db.scalar(select(func.count(Attachment.id))) == 2


@pytest.mark.integration
def test_delivery_and_quality_are_independent_including_concurrent_updates(context) -> None:
    c = context
    initial = reports.get_report(c.report.id, c.project.id, c.db, c.user)
    assert initial.delivery_status == "PENDING_DELIVERY"
    assert initial.quality_status == "PENDING_REVIEW"
    assert reports.reports_summary(c.project.id, c.db, c.user).quality_pending == 1
    completed = {code: "PASS" for code in AUDIT_CRITERIA}
    approved = reports.save_audit(
        c.report.id,
        c.project.id,
        _batch(
            c,
            completed,
            review_status="APPROVED",
            review_note="Revisión previa a registrar entrega",
        ),
        c.request,
        c.db,
        c.user,
    )
    assert approved.quality_status == "APPROVED"
    assert approved.delivery_status == "PENDING_DELIVERY"
    assert c.report.delivered_on is None
    assert reports.reports_summary(c.project.id, c.db, c.user).due_today == 1
    quality_version = approved.quality_version
    audit_version = approved.version
    checked_at = {check.code: check.checked_at for check in c.report.checks}
    delivered = _deliver(c)
    assert delivered.delivery_status == "DELIVERED"
    assert delivered.quality_status == "APPROVED"
    assert delivered.quality_version == quality_version
    assert checked_at == {check.code: check.checked_at for check in c.report.checks}
    filters = reports.list_reports(
        c.project.id,
        c.db,
        c.user,
        delivery_status="DELIVERED",
        quality_status="APPROVED",
        page=1,
        page_size=20,
    )
    assert filters.total == 1
    assert filters.summary.pending_delivery == 0
    assert filters.summary.approved == 1
    assert filters.summary.actionable == 0
    amendment = _batch(c, completed, expected_quality_version=quality_version)
    amendment.expected_version = audit_version  # Delivery advanced the report version only.
    amendment.checks[3].status = "FAIL"
    amendment.checks[3].note = "Corregir ortografía"
    saved = reports.save_audit(c.report.id, c.project.id, amendment, c.request, c.db, c.user)
    assert saved.quality_status == "IN_REVIEW"
    assert saved.delivery_status == "DELIVERED"
    assert c.report.delivered_on == clock.today()
    with pytest.raises(AppError, match="QUALITY_VERSION_CONFLICT"):
        reports.save_audit(c.report.id, c.project.id, amendment, c.request, c.db, c.user)
