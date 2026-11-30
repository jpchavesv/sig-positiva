from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, UploadFile
from starlette.requests import Request

from app.bootstrap import bootstrap_master_data
from app.core.database import Base
from app.core.dependencies import require_project_permission
from app.core.errors import AppError
from app.core.security import hash_password
from app.models import (
    ActivityCatalogItem,
    ActivityClosureCheck,
    ActivityProcedureTask,
    ActivityStatusHistory,
    AdvisorDocument,
    AdvisorProfile,
    Attachment,
    AuditEvent,
    ClientCompany,
    Contact,
    Equipment,
    LegacyStatusMapping,
    ProjectMembership,
    Role,
    ServiceActivity,
    TariffVersion,
    User,
)
from app.modules.advisors.router import (
    create_advisor,
    update_advisor,
    upload_or_replace_advisor_document,
)
from app.modules.auth.router import response_for_user
from app.modules.catalog.router import create_catalog_item
from app.modules.dashboard.router import dashboard
from app.modules.equipment.router import create_equipment, update_equipment
from app.modules.equipment.service import import_equipment_workbook
from app.modules.imports.service import ImportService
from app.modules.intake.router import (
    consolidate_reception_validation,
    create_activity_record,
    delete_activity,
    get_activity,
    list_activities,
    report_execution_points,
    resolve_pending_points,
    update_activity_approval,
    update_operational_data,
)
from app.modules.operations.router import upsert_assignment
from app.modules.procedure.service import instantiate_activity_controls
from app.modules.workflow.service import transition_activity
from app.schemas import (
    ActivityApprovalType,
    ActivityApprovalUpdate,
    ActivityCreateRequest,
    ActivityDeleteRequest,
    ActivityOperationalUpdateRequest,
    AdvisorCreateRequest,
    AdvisorUpdateRequest,
    AssignmentUpsertRequest,
    CatalogItemCreateRequest,
    EquipmentCreateRequest,
    EquipmentUpdateRequest,
    ExecutionPointsRequest,
    PointsResolutionRequest,
    TransitionRequest,
)
from tests.workbook_factory import synthetic_equipment_workbook, synthetic_workbook

VALID_PDF = (
    b"%PDF-1.7\n"
    b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \n"
    b"trailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n45\n%%EOF\n"
)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.integration


@pytest.fixture
def db() -> Session:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL no está configurada")
    engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(engine)


def test_vertical_import_is_idempotent_and_transition_is_audited(db: Session, tmp_path) -> None:
    _, project, role = bootstrap_master_data(db)
    user = User(
        email="admin@example.test",
        full_name="Administradora Sintética",
        password_hash=hash_password("very-secure-demo-password"),
    )
    db.add(user)
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
    db.commit()
    login_response = response_for_user(db, user)
    assert login_response.projects[0].role_code == "ADMIN"
    assert "catalog.manage" in login_response.projects[0].permission_codes

    from app.core.storage import LocalDocumentStorage

    service = ImportService(LocalDocumentStorage(tmp_path))
    content = synthetic_workbook()
    preview = service.preview(db, project.id, "synthetic.xlsx", content)
    assert preview.total_rows == 1
    assert preview.mapped_statuses == {"SCHEDULED": 1}
    first = service.confirm(db, preview.import_id, project.id, user)
    second = service.confirm(db, preview.import_id, project.id, user)
    assert first.created_activities == 1
    assert second.duplicate is True
    assert db.scalar(select(func.count(ServiceActivity.id))) == 1
    assert db.scalar(select(func.count(TariffVersion.id))) == 3
    assert db.scalar(select(func.count(Role.id))) == 8
    assert db.scalar(select(func.count(LegacyStatusMapping.id))) == 17
    assert db.scalar(select(func.count(ActivityProcedureTask.id))) == 94
    assert db.scalar(select(func.count(ActivityClosureCheck.id))) == 16

    activity = db.scalar(select(ServiceActivity))
    assert activity is not None
    assert activity.assignment_status == "SCHEDULED"
    assert activity.positive_unit_rate_snapshot == 100000
    assert activity.oca_unit_rate_snapshot == 50000
    assert activity.rate_snapshot_source == "DERIVED_FROM_LEGACY_TOTAL_DIVIDED_BY_POINTS"
    dashboard_response = dashboard(project.id, db, user)
    assert dashboard_response.positive_value_total == 300000
    assert len(dashboard_response.authorization_summaries) == 1
    assert dashboard_response.authorization_summaries[0].authorization_record == "AUT-DEMO-1"
    assert dashboard_response.authorization_summaries[0].activity_count == 1
    assert dashboard_response.authorization_summaries[0].positive_value_total == 300000
    migrated = db.scalar(
        select(func.count(ActivityProcedureTask.id)).where(
            ActivityProcedureTask.activity_id == activity.id,
            ActivityProcedureTask.status == "MIGRATED",
        )
    )
    assert migrated == 53
    for task in db.scalars(
        select(ActivityProcedureTask).where(
            ActivityProcedureTask.activity_id == activity.id,
            ActivityProcedureTask.phase_order == 5,
        )
    ).all():
        task.status = "COMPLETED"
        task.completion_note = "Control sintético verificado"
    db.commit()
    access = require_project_permission(db, user, project.id, "activity.transition")
    assert "activity.transition" in access.permission_codes
    result = transition_activity(
        db,
        activity,
        TransitionRequest(
            new_status="IN_EXECUTION", reason="Inicio verificado", expected_version=1
        ),
        user,
        "test-request",
    )
    assert result.version == 2
    assert activity.execution_status == "IN_PROGRESS"
    assert db.scalar(select(func.count(ActivityStatusHistory.id))) == 2
    assert db.scalar(select(func.count(AuditEvent.id))) == 3

    with pytest.raises(AppError) as conflict:
        transition_activity(
            db,
            activity,
            TransitionRequest(
                new_status="ACTA_PENDING", reason="Versión antigua", expected_version=1
            ),
            user,
            "test-request-2",
        )
    assert conflict.value.code == "VERSION_CONFLICT"

    resolution_advisor = AdvisorProfile(
        project_id=project.id,
        full_name="Higienista para saldo",
        email="saldo@example.test",
        city="Bogotá",
    )
    db.add(resolution_advisor)
    db.commit()
    upsert_assignment(
        activity.id, project.id,
        AssignmentUpsertRequest(
            advisor_id=resolution_advisor.id,
            status="ACCEPTED",
            external_activity_id="SYNTHETIC-EXECUTION-001",
            uses_oca_equipment=True,
            scheduled_start=datetime.now(UTC),
            location="Sede sintética",
        ),
        Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        db, user,
    )
    points = report_execution_points(
        activity.id,
        project.id,
        ExecutionPointsRequest(
            executed_points=2,
            reason="Ejecución parcial verificada",
            expected_version=activity.version,
        ),
        Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        db,
        user,
    )
    assert points.pending_points == 1
    assert points.resolution_status == "PENDING_REVIEW"
    for task in db.scalars(
        select(ActivityProcedureTask).where(
            ActivityProcedureTask.activity_id == activity.id,
            ActivityProcedureTask.phase_order <= 6,
        )
    ).all():
        task.status = "COMPLETED"
        task.completion_note = "Control sintético completado"
    db.commit()
    transition_activity(
        db, activity,
        TransitionRequest(
            new_status="APPROVALS_PENDING", reason="Inicio de validación independiente",
            expected_version=activity.version,
        ), user, "test-approval-start",
    )
    with pytest.raises(AppError) as unresolved_points:
        transition_activity(
            db,
            activity,
            TransitionRequest(
                new_status="READY_TO_BILL",
                reason="Intento con saldo pendiente",
                expected_version=activity.version,
            ),
            user,
            "test-pending-points",
        )
    assert unresolved_points.value.code == "PENDING_POINTS_RESOLUTION_REQUIRED"
    resolution = resolve_pending_points(
        activity.id,
        project.id,
        PointsResolutionRequest(
            resolution="REASSIGNED",
            target_advisor_id=resolution_advisor.id,
            reason="Saldo entregado a otro higienista",
            expected_version=activity.version,
        ),
        Request({"type": "http", "method": "POST", "path": "/", "headers": []}),
        db,
        user,
    )
    assert resolution.resolution_status == "REASSIGNED"
    assert resolution.resolution_advisor_id == resolution_advisor.id

    native_payload = ActivityCreateRequest(
        authorization_record="AUT-NATIVE-001",
        authorization_date=date.today(),
        company_tax_id="900999888-1",
        company_name="Empresa Nativa Sintética S.A.S.",
        city="Bogotá",
        contact_name="Contacto Empresa",
        contact_email="empresa@example.test",
        eis_name="EIS Regional Sintético",
        eis_contact_name="Contacto EIS",
        eis_contact_email="eis@example.test",
        activity_code=activity.activity_code_snapshot or "",
        activity_description="Esta descripción no debe persistirse",
        authorized_points=2,
    )
    created = create_activity_record(
        project.id,
        native_payload,
        Request({"type": "http", "method": "POST", "path": "/", "headers": []}),
        db,
        user,
    )
    assert created.authorized_points == 2
    native_activity = db.get(ServiceActivity, created.id)
    assert native_activity is not None
    consolidate_reception_validation(
        db,
        native_activity,
        b"%PDF-1.4\n%%EOF",
        "soporte-alissta.pdf",
        user,
        "test-native-support",
        LocalDocumentStorage(tmp_path / "native-support"),
    )
    db.refresh(native_activity)
    catalog_item = db.get(ActivityCatalogItem, native_activity.catalog_item_id)
    assert catalog_item is not None
    assert native_activity.description_snapshot == catalog_item.description
    assert native_activity.eis_legacy == "EIS Regional Sintético"
    assert native_activity.external_activity_id is None
    assert native_activity.workflow_stage == "ASSIGNMENT_IN_PROGRESS"
    assert native_activity.validation_status == "COMPLETED"
    native_version_before_update = native_activity.version
    operational_update = update_operational_data(
        native_activity.id,
        project.id,
        ActivityOperationalUpdateRequest(
            activity_code=native_activity.activity_code_snapshot or "",
            authorized_points=4,
            ops="OPS-EDITADA-001",
            external_activity_number="NUM-EDITADO-001",
            eis_name="EIS Editado",
            notes="Datos corregidos después del alta",
            expected_version=native_activity.version,
        ),
        Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        db,
        user,
    )
    assert operational_update.version > native_version_before_update
    db.refresh(native_activity)
    assert native_activity.authorized_points == 4
    assert native_activity.legacy_ops == "OPS-EDITADA-001"
    assert native_activity.eis_legacy == "EIS Editado"
    eis = db.scalar(
        select(Contact).where(
            Contact.company_id == native_activity.company_id,
            Contact.contact_type == "EIS",
        )
    )
    assert eis is not None
    assert (eis.name, eis.email) == ("Contacto EIS", "eis@example.test")
    assert db.scalar(select(func.count(Attachment.id))) == 1
    completed_validation = db.scalar(
        select(func.count(ActivityProcedureTask.id)).where(
            ActivityProcedureTask.activity_id == native_activity.id,
            ActivityProcedureTask.phase_order == 1,
            ActivityProcedureTask.status == "COMPLETED",
        )
    )
    assert completed_validation == 12
    assert db.scalar(select(func.count(ActivityProcedureTask.id))) == 188
    assert db.scalar(select(func.count(ActivityClosureCheck.id))) == 32

    advisor = AdvisorProfile(
        project_id=project.id,
        full_name="Higienista Sintética",
        email="higienista@example.test",
        city="Bogotá",
    )
    db.add(advisor)
    db.commit()
    start = datetime.now(UTC) + timedelta(days=1)
    assignment = upsert_assignment(
        native_activity.id,
        project.id,
        AssignmentUpsertRequest(
            advisor_id=advisor.id,
            status="ACCEPTED",
            external_activity_id="ACT-EXTERNA-001",
            uses_oca_equipment=True,
            scheduled_start=start,
            location="Sede sintética",
        ),
        Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        db,
        user,
    )
    assert assignment.external_activity_id == "ACT-EXTERNA-001"
    assert assignment.uses_oca_equipment is True
    assert assignment.scheduled_end is None
    db.refresh(native_activity)
    assert native_activity.external_activity_id == "ACT-EXTERNA-001"
    assert native_activity.equipment_source_legacy == "OCA"

    unassigned = upsert_assignment(
        native_activity.id,
        project.id,
        AssignmentUpsertRequest(
            advisor_id=advisor.id,
            status="CANCELLED",
            external_activity_id="ACT-EXTERNA-001",
            uses_oca_equipment=True,
            scheduled_start=start,
            location="Sede sintética",
            expected_version=assignment.version,
        ),
        Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        db,
        user,
    )
    assert unassigned.status == "CANCELLED"
    db.refresh(native_activity)
    assert native_activity.advisor_legacy is None
    assert native_activity.external_activity_id is None
    assert native_activity.assignment_status == "UNASSIGNED"

    equipment_import = import_equipment_workbook(
        db, project.id, user.id, synthetic_equipment_workbook()
    )
    assert equipment_import.created == 2
    assert db.scalar(select(func.count(Equipment.id))) == 2
    repeated_equipment_import = import_equipment_workbook(
        db, project.id, user.id, synthetic_equipment_workbook()
    )
    assert repeated_equipment_import.created == 0
    assert repeated_equipment_import.updated == 0

    invalid_data = native_payload.model_dump()
    invalid_data["authorized_points"] = "1.5"
    with pytest.raises(ValidationError):
        ActivityCreateRequest.model_validate(invalid_data)


def test_operational_workflow_follows_assignment_points_and_validation(db: Session) -> None:
    _, project, role = bootstrap_master_data(db)
    user = User(
        email="workflow-admin@example.test",
        full_name="Administradora Sintética del Flujo",
        password_hash=hash_password("synthetic-workflow-password"),
    )
    company = ClientCompany(
        project_id=project.id, tax_id="WORKFLOW-SYNTHETIC-001",
        legal_name="Empresa Sintética del Flujo",
    )
    advisor = AdvisorProfile(
        project_id=project.id, full_name="Higienista Sintético del Flujo",
        email="workflow-advisor@example.test",
    )
    db.add_all([user, company, advisor])
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
    activity = ServiceActivity(
        project_id=project.id, company_id=company.id,
        workflow_stage="ASSIGNMENT_IN_PROGRESS", authorized_points=Decimal("5"),
    )
    db.add(activity)
    db.flush()
    instantiate_activity_controls(db, activity)
    db.commit()
    request = Request({"type": "http", "method": "PATCH", "path": "/", "headers": []})

    def advance(destination: str) -> None:
        transition_activity(
            db, activity,
            TransitionRequest(
                new_status=destination, reason="Gestión y soporte sintéticos verificados",
                expected_version=activity.version,
            ),
            user, "synthetic-workflow-request",
        )

    with pytest.raises(AppError, match="ACCEPTED_ASSIGNMENT_REQUIRED"):
        advance("SCHEDULED")
    proposed = upsert_assignment(
        activity.id, project.id,
        AssignmentUpsertRequest(
            advisor_id=advisor.id, status="PROPOSED", uses_oca_equipment=True,
            scheduled_start=datetime.now(UTC), location="Sede sintética",
        ), request, db, user,
    )
    assert activity.workflow_stage == "ASSIGNMENT_IN_PROGRESS"
    upsert_assignment(
        activity.id, project.id,
        AssignmentUpsertRequest(
            advisor_id=advisor.id, status="ACCEPTED", uses_oca_equipment=True,
            external_activity_id="WORKFLOW-EXTERNAL-001",
            scheduled_start=datetime.now(UTC), location="Sede sintética",
            expected_version=proposed.version,
        ), request, db, user,
    )
    assert activity.workflow_stage == "SCHEDULED"
    assert activity.assignment_status == "ACCEPTED"
    with pytest.raises(AppError, match="EXECUTED_POINTS_REQUIRED"):
        advance("EXECUTED")
    report_execution_points(
        activity.id, project.id,
        ExecutionPointsRequest(
            executed_points=3, reason="Ejecución parcial soportada",
            expected_version=activity.version,
        ), request, db, user,
    )
    assert activity.workflow_stage == "EXECUTED"
    assert activity.execution_status == "PARTIAL"
    advance("APPROVALS_PENDING")
    with pytest.raises(AppError, match="PENDING_POINTS_RESOLUTION_REQUIRED"):
        advance("READY_TO_BILL")
    update_activity_approval(
        activity.id, "LAB_APPROVAL", project.id,
        ActivityApprovalUpdate(completed=True, expected_version=activity.version),
        request, db, user,
    )
    assert activity.lab_approved_at is not None
    assert activity.client_signed_at is None
    assert activity.eis_approved_at is None
    resolve_pending_points(
        activity.id, project.id,
        PointsResolutionRequest(
            resolution="RELEASED", reason="Liberación aprobada del saldo",
            expected_version=activity.version,
        ), request, db, user,
    )
    for code in ("CLIENT_SIGNATURE", "EIS_APPROVAL"):
        update_activity_approval(
            activity.id, code, project.id,
            ActivityApprovalUpdate(completed=True, expected_version=activity.version),
            request, db, user,
        )
    assert activity.workflow_stage == "READY_TO_BILL"
    assert activity.act_status == "SIGNED"
    assert activity.approval_status == "APPROVED"
    report_execution_points(
        activity.id, project.id,
        ExecutionPointsRequest(
            executed_points=4, reason="Corrección de puntos durante aprobación",
            expected_version=activity.version,
        ), request, db, user,
    )
    assert activity.workflow_stage == "EXECUTED"
    assert activity.approval_status is None
    assert activity.act_status is None
    assert activity.client_signed_at is None
    assert activity.eis_approved_at is None
    assert activity.lab_approved_at is None
    resolve_pending_points(
        activity.id, project.id,
        PointsResolutionRequest(
            resolution="REASSIGNED", target_advisor_id=advisor.id,
            reason="Saldo reasignado y soportado", expected_version=activity.version,
        ), request, db, user,
    )
    for code in ("EIS_APPROVAL", "LAB_APPROVAL", "CLIENT_SIGNATURE"):
        update_activity_approval(
            activity.id, code, project.id,
            ActivityApprovalUpdate(completed=True, expected_version=activity.version),
            request, db, user,
        )
    assert activity.workflow_stage == "READY_TO_BILL"
    assert activity.approval_status == "APPROVED"
    advance("BILLED")
    advance("CLOSED")
    assert activity.closure_status == "COMPLETED"
    assert db.scalar(select(func.count(ActivityProcedureTask.id)).where(
        ActivityProcedureTask.activity_id == activity.id,
        ActivityProcedureTask.status == "PENDING",
    )) > 0
    automatic_history = db.scalars(select(ActivityStatusHistory.new_status).where(
        ActivityStatusHistory.activity_id == activity.id,
    ).order_by(ActivityStatusHistory.created_at)).all()
    assert automatic_history.count("EXECUTED") == 2
    assert "SCHEDULED" in automatic_history
    assert automatic_history[-1] == "CLOSED"


@pytest.mark.parametrize("approval_order", list(permutations((
    "CLIENT_SIGNATURE", "EIS_APPROVAL", "LAB_APPROVAL",
))))
def test_approvals_can_be_received_in_any_order(
    db: Session, approval_order: tuple[ActivityApprovalType, ...],
) -> None:
    _, project, role = bootstrap_master_data(db)
    user = User(
        email="approval-admin@example.test", full_name="Administradora Sintética",
        password_hash=hash_password("synthetic-approval-password"),
    )
    company = ClientCompany(
        project_id=project.id, tax_id="APPROVAL-SYNTHETIC-001",
        legal_name="Empresa Sintética de Aprobaciones",
    )
    db.add_all([user, company])
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
    activity = ServiceActivity(
        project_id=project.id, company_id=company.id, workflow_stage="APPROVALS_PENDING",
        authorized_points=Decimal("3"), executed_points=Decimal("3"),
        points_resolution_status="NOT_REQUIRED",
    )
    db.add(activity)
    db.commit()
    request = Request({"type": "http", "method": "PATCH", "path": "/", "headers": []})
    with pytest.raises(AppError, match="APPROVALS_REQUIRED"):
        transition_activity(
            db, activity,
            TransitionRequest(new_status="READY_TO_BILL", reason="Intento sin aprobaciones",
                              expected_version=activity.version), user, "approval-test",
        )
    for index, code in enumerate(approval_order):
        result = update_activity_approval(
            activity.id, code, project.id,
            ActivityApprovalUpdate(completed=True, expected_version=activity.version),
            request, db, user,
        )
        assert sum(check.completed for check in result.approvals) == index + 1
        assert result.all_approved == (index == 2)
        assert result.workflow_stage == ("READY_TO_BILL" if index == 2 else "APPROVALS_PENDING")
    previous_version = activity.version
    repeated = update_activity_approval(
        activity.id, approval_order[0], project.id,
        ActivityApprovalUpdate(completed=True, expected_version=activity.version),
        request, db, user,
    )
    assert repeated.version == previous_version
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        update_activity_approval(
            activity.id, approval_order[1], project.id,
            ActivityApprovalUpdate(completed=False, expected_version=1), request, db, user,
        )
    revoked = update_activity_approval(
        activity.id, approval_order[0], project.id,
        ActivityApprovalUpdate(completed=False, expected_version=activity.version),
        request, db, user,
    )
    assert revoked.workflow_stage == "APPROVALS_PENDING"
    assert sum(check.completed for check in revoked.approvals) == 2
    assert not revoked.all_approved
    confirmed_events = db.scalar(select(func.count(AuditEvent.id)).where(
        AuditEvent.entity_id == activity.id, AuditEvent.action == "ACTIVITY_APPROVAL_CONFIRMED",
    ))
    assert confirmed_events == 3


def test_activity_deletion_hides_the_record_and_preserves_history_and_documents(
    db: Session,
) -> None:
    _, project, role = bootstrap_master_data(db)
    admin = User(email="delete-admin@example.test", full_name="Administradora Sintética",
                 password_hash=hash_password("synthetic-deletion-password"))
    programmer = User(email="delete-programmer@example.test", full_name="Programadora Sintética",
                      password_hash=hash_password("synthetic-programmer-password"))
    company = ClientCompany(project_id=project.id, tax_id="DELETE-SYNTHETIC-001",
                            legal_name="Empresa Sintética de Eliminación")
    db.add_all([admin, programmer, company])
    db.flush()
    programmer_role = db.scalar(select(Role).where(Role.code == "PROGRAMMER"))
    assert programmer_role is not None
    db.add_all([
        ProjectMembership(project_id=project.id, user_id=admin.id, role_id=role.id),
        ProjectMembership(project_id=project.id, user_id=programmer.id, role_id=programmer_role.id),
    ])
    activity = ServiceActivity(
        project_id=project.id, company_id=company.id, workflow_stage="ASSIGNMENT_IN_PROGRESS",
        authorized_points=Decimal("3"), positive_income_snapshot=Decimal("300"),
    )
    db.add(activity)
    db.flush()
    instantiate_activity_controls(db, activity)
    db.add(ActivityStatusHistory(activity_id=activity.id, previous_status=None,
                                new_status=activity.workflow_stage, changed_by_id=admin.id,
                                reason="Alta sintética para prueba de eliminación"))
    attachment = Attachment(
        project_id=project.id, entity_type="ACTIVITY", entity_id=activity.id,
        original_filename="soporte-sintetico.pdf", storage_key="synthetic/deletion-proof",
        sha256="0" * 64, media_type="application/pdf", size_bytes=10, uploaded_by_id=admin.id,
    )
    db.add(attachment)
    db.commit()
    request = Request({"type": "http", "method": "DELETE", "path": "/", "headers": []})
    payload = ActivityDeleteRequest(reason="Registro duplicado de prueba", expected_version=1)
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        delete_activity(activity.id, project.id, payload, request, db, programmer)
    with pytest.raises(AppError, match="PROJECT_ACCESS_DENIED"):
        delete_activity(activity.id, uuid.uuid4(), payload, request, db, admin)
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        delete_activity(activity.id, project.id,
                        ActivityDeleteRequest(reason="Versión incorrecta", expected_version=2),
                        request, db, admin)
    assert dashboard(project.id, db, admin).total_activities == 1
    removed = delete_activity(activity.id, project.id, payload, request, db, admin)
    assert removed.workflow_stage == "DELETED"
    assert db.get(ServiceActivity, activity.id) is not None
    assert db.get(Attachment, attachment.id) is not None
    assert db.scalar(select(func.count(ActivityProcedureTask.id)).where(
        ActivityProcedureTask.activity_id == activity.id,
    )) > 0
    archived = get_activity(activity.id, project.id, db, admin)
    assert archived.workflow_stage == "DELETED"
    assert archived.history[0].reason == "Alta sintética para prueba de eliminación"
    assert archived.history[-1].new_status == "DELETED"
    listing = list_activities(project.id, db, admin, page=1, page_size=20)
    assert listing.total == 0
    totals = dashboard(project.id, db, admin)
    assert totals.total_activities == 0
    assert totals.positive_value_total == 0
    assert totals.procedure_total == 0
    with pytest.raises(AppError, match="ACTIVITY_DELETED"):
        report_execution_points(activity.id, project.id,
                                ExecutionPointsRequest(executed_points=1, reason="Cambio de prueba",
                                                       expected_version=activity.version),
                                request, db, admin)
    with pytest.raises(AppError, match="ACTIVITY_DELETED"):
        update_activity_approval(activity.id, "EIS_APPROVAL", project.id,
                                 ActivityApprovalUpdate(completed=True,
                                                        expected_version=activity.version),
                                 request, db, admin)
    repeated = delete_activity(activity.id, project.id, payload, request, db, admin)
    assert repeated.version == removed.version
    assert db.scalar(select(func.count(AuditEvent.id)).where(
        AuditEvent.entity_id == activity.id, AuditEvent.action == "ACTIVITY_DELETED",
    )) == 1


def test_saved_points_can_be_corrected_without_losing_audit_or_permissions(db: Session) -> None:
    _, project, admin_role = bootstrap_master_data(db)
    administrator = User(
        email="points-admin@example.test",
        full_name="Administradora Sintética de Puntos",
        password_hash=hash_password("synthetic-password-for-tests"),
    )
    advisor_user = User(
        email="points-user@example.test",
        full_name="Usuario Asesor Sintético",
        password_hash=hash_password("synthetic-password-for-tests"),
    )
    company = ClientCompany(
        project_id=project.id,
        tax_id="SYNTHETIC-POINTS-001",
        legal_name="Empresa Sintética de Puntos",
    )
    advisor = AdvisorProfile(
        project_id=project.id,
        full_name="Asesor Destino Sintético",
        email="points-advisor@example.test",
    )
    db.add_all([administrator, advisor_user, company, advisor])
    db.flush()
    advisor_role = db.scalar(select(Role).where(Role.code == "ADVISOR"))
    assert advisor_role is not None
    db.add_all([
        ProjectMembership(
            project_id=project.id, user_id=administrator.id, role_id=admin_role.id
        ),
        ProjectMembership(
            project_id=project.id, user_id=advisor_user.id, role_id=advisor_role.id
        ),
    ])
    activity = ServiceActivity(
        project_id=project.id,
        company_id=company.id,
        workflow_stage="VALIDATION_PENDING",
        authorized_points=Decimal("5"),
        positive_unit_rate_snapshot=Decimal("100"),
        positive_income_snapshot=Decimal("500"),
    )
    db.add(activity)
    db.commit()
    request = Request({"type": "http", "method": "PATCH", "path": "/", "headers": []})

    with pytest.raises(AppError, match="EXECUTION_POINTS_NOT_ALLOWED"):
        report_execution_points(
            activity.id, project.id,
            ExecutionPointsRequest(
                executed_points=2, reason="Reporte fuera de ejecución",
                expected_version=activity.version,
            ),
            request, db, advisor_user,
        )
    updated = report_execution_points(
        activity.id, project.id,
        ExecutionPointsRequest(
            authorized_points=6, executed_points=3, reason="Corrección administrativa",
            expected_version=activity.version,
        ),
        request, db, administrator,
    )
    assert updated.authorized_points == 6
    assert updated.pending_points == 3
    assert activity.positive_income_snapshot == 600
    initial_resolution = resolve_pending_points(
        activity.id, project.id,
        PointsResolutionRequest(
            resolution="RELEASED", reason="Liberación inicial del saldo",
            expected_version=activity.version,
        ),
        request, db, administrator,
    )
    preserved = report_execution_points(
        activity.id, project.id,
        ExecutionPointsRequest(
            authorized_points=6, executed_points=3, reason="Confirmación sin cambiar cantidades",
            expected_version=activity.version,
        ),
        request, db, administrator,
    )
    assert preserved.resolution_status == "RELEASED"
    assert preserved.resolved_at == initial_resolution.resolved_at
    corrected_resolution = resolve_pending_points(
        activity.id, project.id,
        PointsResolutionRequest(
            resolution="REASSIGNED", target_advisor_id=advisor.id,
            reason="Corrección: reasignar el saldo",
            expected_version=activity.version,
        ),
        request, db, administrator,
    )
    assert corrected_resolution.resolution_advisor_id == advisor.id

    with pytest.raises(AppError, match="EXECUTED_POINTS_EXCEED_AUTHORIZED"):
        report_execution_points(
            activity.id, project.id,
            ExecutionPointsRequest(
                authorized_points=2, executed_points=3, reason="Cantidad inválida",
                expected_version=activity.version,
            ),
            request, db, administrator,
        )
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        report_execution_points(
            activity.id, project.id,
            ExecutionPointsRequest(
                executed_points=4, reason="Edición con versión antigua", expected_version=1,
            ),
            request, db, administrator,
        )
    changed = report_execution_points(
        activity.id, project.id,
        ExecutionPointsRequest(
            executed_points=4, reason="Corrección de puntos ejecutados",
            expected_version=activity.version,
        ),
        request, db, administrator,
    )
    assert changed.pending_points == 2
    assert changed.resolution_status == "PENDING_REVIEW"
    assert changed.resolution_advisor_id is None
    assert changed.resolved_at is None
    assert activity.positive_income_snapshot == 600
    audit = db.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == activity.id,
            AuditEvent.action == "EXECUTION_POINTS_UPDATED",
        ).order_by(AuditEvent.created_at.desc())
    )
    assert audit is not None
    assert audit.changes["resolution"]["from"]["status"] == "REASSIGNED"

    activity.workflow_stage = "IN_EXECUTION"
    db.commit()
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        report_execution_points(
            activity.id, project.id,
            ExecutionPointsRequest(
                authorized_points=7, executed_points=4,
                reason="El asesor no edita la autorización", expected_version=activity.version,
            ),
            request, db, advisor_user,
        )
    activity.workflow_stage = "CLOSED"
    db.commit()
    with pytest.raises(AppError, match="TERMINAL_ACTIVITY_LOCKED"):
        report_execution_points(
            activity.id, project.id,
            ExecutionPointsRequest(
                executed_points=5, reason="Intento tras el cierre",
                expected_version=activity.version,
            ),
            request, db, administrator,
        )
    with pytest.raises(AppError, match="TERMINAL_ACTIVITY_LOCKED"):
        resolve_pending_points(
            activity.id, project.id,
            PointsResolutionRequest(
                resolution="RELEASED", reason="Intento tras el cierre",
                expected_version=activity.version,
            ),
            request, db, administrator,
        )


def test_advisor_documents_and_equipment_custody_are_transactional(
    db: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, project, role = bootstrap_master_data(db)
    user = User(
        email="catalog-admin@example.test",
        full_name="Administradora de Catálogos",
        password_hash=hash_password("very-secure-demo-password"),
    )
    db.add(user)
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
    db.commit()
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})

    catalog_response = create_catalog_item(
        project.id,
        CatalogItemCreateRequest(
            code="hig-test-001",
            description="Medición higiénica sintética",
            declared_minimum_points=3,
            written_minimum_points=3,
        ),
        request,
        db,
        user,
    )
    assert catalog_response.code == "HIG-TEST-001"
    assert catalog_response.review_status == "PROVISIONAL"

    advisor_response = create_advisor(
        project.id,
        AdvisorCreateRequest(
            full_name="Higienista de Prueba",
            document_number="00123-A",
            email="catalog-advisor@example.test",
            city="Bogotá",
            license_number="LIC-SYNTHETIC",
        ),
        request,
        db,
        user,
    )
    with pytest.raises(AppError, match="ADVISOR_IDENTITY_CONFLICT"):
        create_advisor(
            project.id,
            AdvisorCreateRequest(
                full_name="Otra Higienista",
                document_number="00123-A",
                email="other-advisor@example.test",
            ),
            request,
            db,
            user,
        )

    advisor_response = update_advisor(
        advisor_response.id,
        project.id,
        AdvisorUpdateRequest(
            city="Medellín",
            expected_version=advisor_response.version,
        ),
        request,
        db,
        user,
    )
    advisor = db.get(AdvisorProfile, advisor_response.id)
    assert advisor is not None
    assert advisor.document_number == "00123-A"
    assert advisor.license_number == "LIC-SYNTHETIC"

    monkeypatch.setattr(
        "app.modules.advisors.router.get_settings",
        lambda: SimpleNamespace(max_upload_mb=1, storage_path=tmp_path / "advisor-documents"),
    )

    def upload(content: bytes, filename: str = "eps.pdf"):
        file = UploadFile(
            BytesIO(content),
            filename=filename,
            headers=Headers({"content-type": "application/pdf"}),
        )
        return asyncio.run(
            upload_or_replace_advisor_document(
                advisor_response.id,
                "EPS_CERTIFICATE",
                project.id,
                file,
                request,
                db,
                user,
            )
        )

    first_document = upload(VALID_PDF)
    with pytest.raises(AppError, match="INVALID_PDF_STRUCTURE"):
        upload(b"%PDF-1.7\n%%EOF")
    current_after_failure = db.scalar(
        select(AdvisorDocument).where(
            AdvisorDocument.id == first_document.id,
            AdvisorDocument.replaced_at.is_(None),
        )
    )
    assert current_after_failure is not None

    second_document = upload(VALID_PDF + b"\n")
    assert second_document.id != first_document.id
    assert (
        db.scalar(
            select(func.count(AdvisorDocument.id)).where(
                AdvisorDocument.advisor_id == advisor.id
            )
        )
        == 2
    )
    assert (
        db.scalar(
            select(func.count(AdvisorDocument.id)).where(
                AdvisorDocument.advisor_id == advisor.id,
                AdvisorDocument.replaced_at.is_(None),
            )
        )
        == 1
    )

    created_equipment = create_equipment(
        project.id,
        EquipmentCreateRequest(
            ownership_type="OCA",
            owner_name="Responsable de bodega",
            equipment_name="Sonómetro de prueba",
            serial_number="SYNTHETIC-001",
        ),
        request,
        db,
        user,
    )
    assert created_equipment.owner_name == "Responsable de bodega"
    equipment = db.get(Equipment, created_equipment.id)
    assert equipment is not None
    with pytest.raises(AppError, match="RESPONSIBLE_ADVISOR_REQUIRED"):
        update_equipment(
            equipment.id,
            project.id,
            EquipmentUpdateRequest(
                ownership_type="FREELANCE",
                expected_version=equipment.version,
            ),
            request,
            db,
            user,
        )

    equipment_response = update_equipment(
        equipment.id,
        project.id,
        EquipmentUpdateRequest(
            ownership_type="FREELANCE",
            responsible_advisor_id=advisor.id,
            calibration_provider="Laboratorio Sintético",
            next_calibration_date=date(2000, 1, 1),
            is_active=False,
            expected_version=equipment.version,
        ),
        request,
        db,
        user,
    )
    assert equipment_response.owner_name == advisor.full_name
    assert equipment_response.is_active is False
    assert equipment_response.calibration_status == "EXPIRED"

    equipment_response = update_equipment(
        equipment.id,
        project.id,
        EquipmentUpdateRequest(
            ownership_type="OCA",
            owner_name="Responsable OCA de prueba",
            expected_version=equipment_response.version,
        ),
        request,
        db,
        user,
    )
    assert equipment_response.responsible_advisor_id is None
    assert equipment_response.owner_name == "Responsable OCA de prueba"
