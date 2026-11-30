from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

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
    CatalogItemCreateRequest,
    CatalogItemResponse,
    CatalogItemUpdateRequest,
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
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    include_inactive: bool = False,
) -> list[CatalogItemResponse]:
    require_project_permission(db, user, project_id, "catalog.read")
    query = select(ActivityCatalogItem).where(ActivityCatalogItem.project_id == project_id)
    if not include_inactive:
        query = query.where(ActivityCatalogItem.is_active.is_(True))
    records = db.scalars(query.order_by(ActivityCatalogItem.code)).all()
    return [CatalogItemResponse.model_validate(record) for record in records]


@router.post("/activities", response_model=CatalogItemResponse, status_code=status.HTTP_201_CREATED)
def create_catalog_item(
    project_id: uuid.UUID,
    payload: CatalogItemCreateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> CatalogItemResponse:
    require_project_permission(db, user, project_id, "catalog.manage")
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(ActivityCatalogItem).where(
            ActivityCatalogItem.project_id == project_id,
            func.upper(ActivityCatalogItem.code) == code,
        )
    )
    if existing is not None:
        raise AppError("CATALOG_CODE_CONFLICT", "El código de actividad ya existe", 409)
    item = ActivityCatalogItem(
        project_id=project_id,
        code=code,
        description=payload.description.strip(),
        declared_minimum_points=payload.declared_minimum_points,
        written_minimum_points=payload.written_minimum_points,
        review_status="PROVISIONAL",
        is_active=payload.is_active,
    )
    db.add(item)
    try:
        db.flush()
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="activity_catalog_item",
                entity_id=item.id,
                action="CATALOG_ITEM_CREATED",
                reason="Alta administrativa de código de actividad",
                changes={"to": _catalog_snapshot(item)},
                request_id=getattr(request.state, "request_id", None),
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError("CATALOG_CODE_CONFLICT", "El código de actividad ya existe", 409) from None
    db.refresh(item)
    return CatalogItemResponse.model_validate(item)


def _catalog_snapshot(item: ActivityCatalogItem) -> dict[str, object]:
    return {
        "code": item.code,
        "description": item.description,
        "declared_minimum_points": str(item.declared_minimum_points)
        if item.declared_minimum_points is not None
        else None,
        "written_minimum_points": str(item.written_minimum_points)
        if item.written_minimum_points is not None
        else None,
        "is_active": item.is_active,
        "review_status": item.review_status,
    }


@router.patch("/activities/{item_id}", response_model=CatalogItemResponse)
def update_catalog_item(
    item_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: CatalogItemUpdateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> CatalogItemResponse:
    require_project_permission(db, user, project_id, "catalog.manage")
    item = db.scalar(
        select(ActivityCatalogItem)
        .where(
            ActivityCatalogItem.id == item_id,
            ActivityCatalogItem.project_id == project_id,
        )
        .with_for_update()
    )
    if item is None:
        raise AppError(
            "CATALOG_ITEM_NOT_FOUND", "No existe la actividad en el catálogo del proyecto.", 404
        )
    if item.version != payload.expected_version:
        raise AppError(
            "VERSION_CONFLICT", "El catálogo cambió. Actualice la ficha antes de guardar.", 409
        )
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(ActivityCatalogItem.id).where(
            ActivityCatalogItem.project_id == project_id,
            func.upper(ActivityCatalogItem.code) == code,
            ActivityCatalogItem.id != item.id,
        )
    )
    if existing is not None:
        raise AppError("CATALOG_CODE_CONFLICT", "El código de actividad ya existe.", 409)
    previous = _catalog_snapshot(item)
    item.code, item.description = code, payload.description.strip()
    item.declared_minimum_points = payload.declared_minimum_points
    item.written_minimum_points = payload.written_minimum_points
    item.is_active = payload.is_active
    current = _catalog_snapshot(item)
    if current == previous:
        return CatalogItemResponse.model_validate(item)
    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="activity_catalog_item",
            entity_id=item.id,
            action="CATALOG_ITEM_UPDATED",
            reason="Edición administrativa de actividad y mínimos del catálogo",
            changes={"from": previous, "to": current},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "Otro usuario modificó el catálogo. Actualice la ficha.", 409
        ) from None
    except IntegrityError:
        db.rollback()
        raise AppError("CATALOG_CODE_CONFLICT", "El código de actividad ya existe.", 409) from None
    db.refresh(item)
    return CatalogItemResponse.model_validate(item)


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
