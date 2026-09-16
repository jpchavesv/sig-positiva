from __future__ import annotations

import uuid

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.models import (
    ActivityCatalogItem,
    AuditEvent,
    BusinessRule,
    LegacyStatusMapping,
    WorkflowStatus,
)
from app.schemas import (
    BusinessRuleResponse,
    CatalogItemResponse,
    LegacyStatusMappingResponse,
    LegacyStatusMappingUpdate,
)

router = APIRouter(prefix="/catalog", tags=["catálogo"])
SUBSTATUS_FIELDS = {
    "validation_status",
    "assignment_status",
    "execution_status",
    "act_status",
    "report_status",
    "approval_status",
    "payables_status",
    "billing_status",
    "closure_status",
}


@router.get("/business-rules", response_model=list[BusinessRuleResponse])
def list_rules(
    project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> list[BusinessRuleResponse]:
    require_project_permission(db, user, project_id, "catalog.read")
    records = db.scalars(
        select(BusinessRule)
        .where(BusinessRule.project_id == project_id)
        .order_by(BusinessRule.key, BusinessRule.version.desc())
    ).all()
    return [BusinessRuleResponse.model_validate(record) for record in records]


@router.get("/activities", response_model=list[CatalogItemResponse])
def list_catalog(
    project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> list[CatalogItemResponse]:
    require_project_permission(db, user, project_id, "catalog.read")
    records = db.scalars(
        select(ActivityCatalogItem)
        .where(ActivityCatalogItem.project_id == project_id)
        .order_by(ActivityCatalogItem.code)
    ).all()
    return [CatalogItemResponse.model_validate(record) for record in records]


@router.get("/legacy-status-mappings", response_model=list[LegacyStatusMappingResponse])
def list_legacy_status_mappings(
    project_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> list[LegacyStatusMappingResponse]:
    require_project_permission(db, user, project_id, "catalog.read")
    records = db.scalars(
        select(LegacyStatusMapping)
        .where(LegacyStatusMapping.project_id == project_id)
        .order_by(LegacyStatusMapping.legacy_value)
    ).all()
    return [LegacyStatusMappingResponse.model_validate(record) for record in records]


@router.patch("/legacy-status-mappings/{mapping_id}", response_model=LegacyStatusMappingResponse)
def update_legacy_status_mapping(
    mapping_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: LegacyStatusMappingUpdate,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> LegacyStatusMappingResponse:
    require_project_permission(db, user, project_id, "catalog.manage")
    mapping = db.scalar(
        select(LegacyStatusMapping).where(
            LegacyStatusMapping.id == mapping_id,
            LegacyStatusMapping.project_id == project_id,
        )
    )
    if mapping is None:
        raise AppError("STATUS_MAPPING_NOT_FOUND", "No existe el mapeo solicitado", 404)
    if db.get(WorkflowStatus, payload.workflow_stage) is None:
        raise AppError("UNKNOWN_WORKFLOW_STAGE", "La etapa de destino no existe", 422)
    if payload.substatus_field and payload.substatus_field not in SUBSTATUS_FIELDS:
        raise AppError("INVALID_SUBSTATUS_FIELD", "El campo de subestado no está permitido", 422)
    if bool(payload.substatus_field) != bool(payload.substatus_value):
        raise AppError(
            "INCOMPLETE_SUBSTATUS_MAPPING",
            "Campo y valor de subestado deben informarse juntos",
            422,
        )
    previous = {
        "workflow_stage": mapping.workflow_stage,
        "substatus_field": mapping.substatus_field,
        "substatus_value": mapping.substatus_value,
        "is_active": mapping.is_active,
    }
    mapping.workflow_stage = payload.workflow_stage
    mapping.substatus_field = payload.substatus_field
    mapping.substatus_value = payload.substatus_value
    mapping.is_active = payload.is_active
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="legacy_status_mapping",
            entity_id=mapping.id,
            action="STATUS_MAPPING_UPDATED",
            reason="Actualización administrativa del mapeo heredado",
            changes={"from": previous, "to": payload.model_dump()},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    db.commit()
    db.refresh(mapping)
    return LegacyStatusMappingResponse.model_validate(mapping)
