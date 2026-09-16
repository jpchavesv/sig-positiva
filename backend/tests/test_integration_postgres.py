from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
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
    AdvisorProfile,
    Attachment,
    AuditEvent,
    Contact,
    Equipment,
    LegacyStatusMapping,
    ProjectMembership,
    Role,
    ServiceActivity,
    TariffVersion,
    User,
)
from app.modules.auth.router import response_for_user
from app.modules.equipment.service import import_equipment_workbook
from app.modules.imports.service import ImportService
from app.modules.intake.router import consolidate_reception_validation, create_activity_record
from app.modules.operations.router import upsert_assignment
from app.modules.workflow.service import transition_activity
from app.schemas import ActivityCreateRequest, AssignmentUpsertRequest, TransitionRequest
from tests.workbook_factory import synthetic_equipment_workbook, synthetic_workbook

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
    assert db.scalar(select(func.count(ActivityProcedureTask.id))) == 97
    assert db.scalar(select(func.count(ActivityClosureCheck.id))) == 16

    activity = db.scalar(select(ServiceActivity))
    assert activity is not None
    assert activity.assignment_status == "SCHEDULED"
    assert activity.positive_unit_rate_snapshot == 100000
    assert activity.oca_unit_rate_snapshot == 50000
    assert activity.rate_snapshot_source == "DERIVED_FROM_LEGACY_TOTAL_DIVIDED_BY_POINTS"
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
    assert native_activity.workflow_stage == "VALIDATION_PENDING"
    assert native_activity.validation_status == "COMPLETED"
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
    assert db.scalar(select(func.count(ActivityProcedureTask.id))) == 194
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
