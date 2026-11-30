from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.bootstrap import bootstrap_master_data
from app.core.database import Base
from app.core.errors import AppError
from app.models import (
    ActivityCatalogItem,
    AuditEvent,
    ClientCompany,
    Project,
    ProjectMembership,
    Role,
    ServiceActivity,
    User,
)
from app.modules.catalog.router import create_catalog_item, list_catalog, update_catalog_item
from app.modules.intake.router import create_activity_record
from app.schemas import ActivityCreateRequest, CatalogItemCreateRequest, CatalogItemUpdateRequest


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
        organization, project, role = bootstrap_master_data(db)
        user = User(
            email="catalog-manager@example.test",
            full_name="Administradora Sintética",
            password_hash="unused-test-hash",
        )
        reader = User(
            email="catalog-reader@example.test",
            full_name="Auditor Sintético",
            password_hash="unused-test-hash",
        )
        db.add_all([user, reader])
        db.flush()
        reader_role = db.scalar(select(Role).where(Role.code == "AUDITOR"))
        db.add_all(
            [
                ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id),
                ProjectMembership(project_id=project.id, user_id=reader.id, role_id=reader_role.id),
            ]
        )
        db.commit()
        yield SimpleNamespace(
            db=db,
            project=project,
            organization=organization,
            role=role,
            user=user,
            reader=reader,
            request=Request({"type": "http", "method": "PATCH", "path": "/", "headers": []}),
        )
    Base.metadata.drop_all(engine)
    engine.dispose()


def _create(c, code="SYN-512", active=True):
    return create_catalog_item(
        c.project.id,
        CatalogItemCreateRequest(
            code=code,
            description="Actividad sintética de catálogo",
            declared_minimum_points="3.50",
            written_minimum_points="4.25",
            is_active=active,
        ),
        c.request,
        c.db,
        c.user,
    )


def _update(c, item, **values):
    payload = item.model_dump(exclude={"id", "review_status", "version"})
    payload.update(values)
    return update_catalog_item(
        item.id,
        c.project.id,
        CatalogItemUpdateRequest(**payload, expected_version=item.version),
        c.request,
        c.db,
        c.user,
    )


@pytest.mark.integration
def test_catalog_edits_minima_and_state_without_rewriting_existing_activities(context) -> None:
    c = context
    created = _create(c, "syn-512")
    assert created.code == "SYN-512" and created.version == 1 and created.is_active
    company = ClientCompany(
        project_id=c.project.id, legal_name="Empresa Sintética", tax_id="SYN-CATALOG"
    )
    c.db.add(company)
    c.db.flush()
    activity = ServiceActivity(
        project_id=c.project.id,
        company_id=company.id,
        catalog_item_id=created.id,
        activity_code_snapshot=created.code,
        description_snapshot="Descripción histórica sintética",
        authorized_points=Decimal("8"),
        workflow_stage="ASSIGNMENT_IN_PROGRESS",
    )
    c.db.add(activity)
    c.db.commit()
    changed = _update(
        c,
        created,
        code="SYN-513",
        description="Nueva descripción sintética",
        declared_minimum_points="5.50",
        written_minimum_points="7.25",
    )
    assert changed.version == 2
    assert changed.declared_minimum_points == Decimal("5.50")
    assert changed.written_minimum_points == Decimal("7.25")
    c.db.refresh(activity)
    assert activity.activity_code_snapshot == "SYN-512"
    assert activity.description_snapshot == "Descripción histórica sintética"
    assert activity.authorized_points == Decimal("8")
    inactive = _update(c, changed, is_active=False)
    assert list_catalog(c.project.id, c.db, c.reader) == []
    assert len(list_catalog(c.project.id, c.db, c.reader, include_inactive=True)) == 1
    assert _update(c, inactive, is_active=True).is_active
    event = c.db.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == "CATALOG_ITEM_UPDATED")
        .order_by(AuditEvent.created_at)
    )
    assert event.changes["from"]["written_minimum_points"] == "4.25"
    assert event.changes["to"]["written_minimum_points"] == "7.25"
    assert c.db.scalar(select(func.count(ActivityCatalogItem.id))) == 1


@pytest.mark.integration
def test_catalog_rejects_duplicates_stale_versions_and_unauthorized_edits(context) -> None:
    c = context
    first = _create(c)
    second = _create(c, "SYN-514")
    with pytest.raises(AppError, match="CATALOG_CODE_CONFLICT"):
        _create(c, "syn-512")
    with pytest.raises(AppError, match="CATALOG_CODE_CONFLICT"):
        _update(c, second, code="syn-512")
    changed = _update(c, first, written_minimum_points=None)
    assert changed.written_minimum_points is None
    with pytest.raises(AppError, match="VERSION_CONFLICT"):
        _update(c, first, description="Edición obsoleta sintética")
    payload = CatalogItemUpdateRequest(
        code=changed.code, description=changed.description, expected_version=changed.version
    )
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        update_catalog_item(changed.id, c.project.id, payload, c.request, c.db, c.reader)
    with pytest.raises(AppError, match="PERMISSION_DENIED"):
        create_catalog_item(
            c.project.id,
            CatalogItemCreateRequest(code="SYN-READ", description="Sin permiso"),
            c.request,
            c.db,
            c.reader,
        )
    other = Project(
        organization_id=c.organization.id, code="SYN-OTHER", name="Otro proyecto sintético"
    )
    c.db.add(other)
    c.db.flush()
    c.db.add(ProjectMembership(project_id=other.id, user_id=c.user.id, role_id=c.role.id))
    c.db.commit()
    with pytest.raises(AppError, match="CATALOG_ITEM_NOT_FOUND"):
        update_catalog_item(changed.id, other.id, payload, c.request, c.db, c.user)


@pytest.mark.integration
def test_disabled_catalog_code_cannot_be_used_for_new_activities(context) -> None:
    c = context
    item = _create(c, active=False)
    payload = ActivityCreateRequest(
        authorization_record="SYN-AUT",
        authorization_date=date(2026, 1, 1),
        company_tax_id="SYN-NEW",
        company_name="Empresa Sintética",
        city="Bogotá",
        contact_name="Contacto Sintético",
        eis_name="Ejecutiva Sintética",
        eis_contact_name="Contacto EIS Sintético",
        eis_contact_email="eis@example.test",
        activity_code=item.code,
        activity_description="Descripción sintética",
        authorized_points=5,
    )
    with pytest.raises(AppError, match="CATALOG_ITEM_INACTIVE"):
        create_activity_record(c.project.id, payload, c.request, c.db, c.user)
    c.db.rollback()
    assert c.db.scalar(select(func.count(ServiceActivity.id))) == 0


@pytest.mark.parametrize("value", ["0", "-1", "1.234", "10000000000", "NaN", "Infinity"])
def test_minima_respect_precision_and_positive_numeric_limits(value: str) -> None:
    with pytest.raises(ValidationError):
        CatalogItemCreateRequest(
            code="SYN-TEST", description="Actividad sintética", written_minimum_points=value
        )
