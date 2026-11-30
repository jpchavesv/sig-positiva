from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.sql.elements import ColumnElement

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.core.errors import AppError
from app.models import AdvisorProfile, AuditEvent, Equipment
from app.modules.equipment.service import (
    add_months,
    calibration_alert,
    calibration_status,
)
from app.schemas import (
    EquipmentCreateRequest,
    EquipmentNotificationSummary,
    EquipmentResponse,
    EquipmentUpdateRequest,
    EquipmentWarning,
)

router = APIRouter(prefix="/equipment", tags=["equipos"])
BOGOTA = ZoneInfo("America/Bogota")
AlertLevel = Literal["OVERDUE", "ONE_WEEK", "ONE_MONTH", "TWO_MONTHS", "CURRENT", "NO_DATE"]
CalibrationStatus = Literal["VALID", "EXPIRED", "UNKNOWN"]


def _warning(equipment: Equipment, alert_level: str) -> list[EquipmentWarning]:
    due_date = equipment.next_calibration_date
    if alert_level == "NO_DATE":
        return [
            EquipmentWarning(
                code="CALIBRATION_DATE_MISSING",
                reason="El equipo no tiene fecha de próxima calibración",
                related_date=None,
            )
        ]
    reasons = {
        "OVERDUE": "La calibración está vencida",
        "ONE_WEEK": "La calibración vence dentro de siete días",
        "ONE_MONTH": "La calibración vence dentro de un mes",
        "TWO_MONTHS": "La calibración vence dentro de dos meses",
    }
    if alert_level not in reasons:
        return []
    return [
        EquipmentWarning(
            code=f"CALIBRATION_{alert_level}",
            reason=reasons[alert_level],
            related_date=due_date,
        )
    ]


def _response(equipment: Equipment, today: date) -> EquipmentResponse:
    alert = calibration_alert(equipment.next_calibration_date, today)
    provider = equipment.calibration_provider or equipment.laboratory
    owner_name = (
        equipment.responsible_advisor.full_name
        if equipment.responsible_advisor is not None
        else equipment.owner_name
    )
    condition = cast(
        CalibrationStatus, calibration_status(equipment.next_calibration_date, today)
    )
    return EquipmentResponse(
        id=equipment.id,
        ownership_type=cast(Literal["OCA", "FREELANCE"], equipment.ownership_type),
        responsible_advisor_id=equipment.responsible_advisor_id,
        owner_name=owner_name,
        equipment_name=equipment.equipment_name,
        brand=equipment.brand,
        model=equipment.model,
        serial_number=equipment.serial_number,
        calibration_provider=provider,
        # Alias temporal para el frontend actual; el valor fuente original se conserva.
        laboratory=provider,
        calibration_service=equipment.calibration_service,
        certificate_number=equipment.certificate_number,
        calibration_date=equipment.calibration_date,
        next_calibration_date=equipment.next_calibration_date,
        alert_level=alert.level,
        alert_label=alert.label,
        days_until_due=alert.days_until_due,
        calibration_status=condition,
        warnings=_warning(equipment, alert.level),
        is_active=equipment.is_active,
        version=equipment.version,
    )


def _calibration_filter(
    status_value: CalibrationStatus | None,
    alert_level: AlertLevel | None,
    today: date,
) -> ColumnElement[bool] | None:
    due = Equipment.next_calibration_date
    if status_value == "UNKNOWN":
        return due.is_(None)
    if status_value == "EXPIRED":
        return due < today
    if status_value == "VALID":
        return due >= today
    if alert_level == "NO_DATE":
        return due.is_(None)
    if alert_level == "OVERDUE":
        return due < today
    if alert_level == "ONE_WEEK":
        return (due >= today) & (due <= today + timedelta(days=7))
    first_month = add_months(today, 1)
    second_month = add_months(today, 2)
    if alert_level == "ONE_MONTH":
        return (due > today + timedelta(days=7)) & (due <= first_month)
    if alert_level == "TWO_MONTHS":
        return (due > first_month) & (due <= second_month)
    if alert_level == "CURRENT":
        return due > second_month
    return None


def _equipment_or_404(
    db: DbSession, project_id: uuid.UUID, equipment_id: uuid.UUID
) -> Equipment:
    equipment = db.scalar(
        select(Equipment)
        .options(selectinload(Equipment.responsible_advisor))
        .where(Equipment.id == equipment_id, Equipment.project_id == project_id)
    )
    if equipment is None:
        raise AppError("EQUIPMENT_NOT_FOUND", "No existe el equipo solicitado", 404)
    return equipment


@router.get("", response_model=list[EquipmentResponse])
def list_equipment(
    project_id: uuid.UUID,
    response: Response,
    db: DbSession,
    user: CurrentUser,
    ownership_type: Literal["OCA", "FREELANCE"] | None = None,
    responsible_advisor_id: uuid.UUID | None = None,
    owner: str | None = None,
    calibration_provider: str | None = None,
    is_active: bool | None = None,
    include_inactive: bool = False,
    calibration_status_filter: Annotated[
        CalibrationStatus | None, Query(alias="calibration_status")
    ] = None,
    alert_level: AlertLevel | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EquipmentResponse]:
    access = require_project_permission(db, user, project_id, "equipment.read")
    requests_inactive = include_inactive or is_active is False
    if requests_inactive and "equipment.manage" not in access.permission_codes:
        raise AppError(
            "PERMISSION_DENIED", "No tiene permiso para consultar equipos inactivos", 403
        )
    if calibration_status_filter is not None and alert_level is not None:
        raise AppError(
            "INVALID_EQUIPMENT_FILTER",
            "Use condición de calibración o nivel de alerta, no ambos",
            422,
        )

    query = select(Equipment).where(Equipment.project_id == project_id)
    if is_active is not None:
        query = query.where(Equipment.is_active.is_(is_active))
    elif not include_inactive:
        query = query.where(Equipment.is_active.is_(True))
    if ownership_type:
        query = query.where(Equipment.ownership_type == ownership_type)
    if responsible_advisor_id:
        query = query.where(Equipment.responsible_advisor_id == responsible_advisor_id)
    if owner and owner.strip():
        query = query.where(Equipment.owner_name == owner.strip())
    if calibration_provider and calibration_provider.strip():
        provider = calibration_provider.strip()
        query = query.where(
            or_(
                Equipment.calibration_provider == provider,
                (Equipment.calibration_provider.is_(None)) & (Equipment.laboratory == provider),
            )
        )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Equipment.equipment_name.ilike(term),
                Equipment.brand.ilike(term),
                Equipment.model.ilike(term),
                Equipment.serial_number.ilike(term),
            )
        )
    today = datetime.now(BOGOTA).date()
    condition = _calibration_filter(calibration_status_filter, alert_level, today)
    if condition is not None:
        query = query.where(condition)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(
        query.options(selectinload(Equipment.responsible_advisor))
        .order_by(
            Equipment.next_calibration_date.asc().nulls_last(),
            Equipment.equipment_name,
            Equipment.id,
        )
        .offset(offset)
        .limit(limit)
    ).all()
    response.headers["X-Total-Count"] = str(total)
    return [_response(item, today) for item in items]


@router.get("/notifications/summary", response_model=EquipmentNotificationSummary)
def equipment_notification_summary(
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> EquipmentNotificationSummary:
    require_project_permission(db, user, project_id, "equipment.read")
    items = db.scalars(
        select(Equipment).where(
            Equipment.project_id == project_id,
            Equipment.is_active.is_(True),
        )
    ).all()
    today = datetime.now(BOGOTA).date()
    counts = {
        "OVERDUE": 0,
        "ONE_WEEK": 0,
        "ONE_MONTH": 0,
        "TWO_MONTHS": 0,
        "NO_DATE": 0,
    }
    for item in items:
        level = calibration_alert(item.next_calibration_date, today).level
        if level in counts:
            counts[level] += 1
    return EquipmentNotificationSummary(
        total_active=len(items),
        actionable=sum(
            counts[level]
            for level in ("OVERDUE", "ONE_WEEK", "ONE_MONTH", "TWO_MONTHS")
        ),
        overdue=counts["OVERDUE"],
        one_week=counts["ONE_WEEK"],
        one_month=counts["ONE_MONTH"],
        two_months=counts["TWO_MONTHS"],
        missing_date=counts["NO_DATE"],
    )


@router.get("/{equipment_id}", response_model=EquipmentResponse)
def get_equipment(
    equipment_id: uuid.UUID,
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
) -> EquipmentResponse:
    require_project_permission(db, user, project_id, "equipment.read")
    equipment = _equipment_or_404(db, project_id, equipment_id)
    return _response(equipment, datetime.now(BOGOTA).date())


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


@router.post("", response_model=EquipmentResponse, status_code=status.HTTP_201_CREATED)
def create_equipment(
    project_id: uuid.UUID,
    payload: EquipmentCreateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> EquipmentResponse:
    require_project_permission(db, user, project_id, "equipment.manage")
    serial_number = payload.serial_number.strip()
    duplicate = db.scalar(
        select(Equipment.id).where(
            Equipment.project_id == project_id,
            func.lower(Equipment.serial_number) == serial_number.lower(),
        )
    )
    if duplicate is not None:
        raise AppError("EQUIPMENT_SERIAL_CONFLICT", "Ya existe un equipo con este serial", 409)

    responsible: AdvisorProfile | None = None
    responsible_advisor_id = payload.responsible_advisor_id
    owner_name = _optional_text(payload.owner_name)
    if payload.ownership_type == "OCA":
        if responsible_advisor_id is not None:
            raise AppError(
                "INVALID_EQUIPMENT_CUSTODY",
                "Un equipo ubicado en OCA no puede tener un higienista responsable",
                422,
            )
        responsible_advisor_id = None
    else:
        if responsible_advisor_id is None:
            raise AppError(
                "RESPONSIBLE_ADVISOR_REQUIRED",
                "Seleccione el responsable o dueño del equipo",
                422,
            )
        responsible = db.scalar(
            select(AdvisorProfile).where(
                AdvisorProfile.id == responsible_advisor_id,
                AdvisorProfile.project_id == project_id,
                AdvisorProfile.is_active.is_(True),
            )
        )
        if responsible is None:
            raise AppError(
                "RESPONSIBLE_ADVISOR_NOT_FOUND",
                "El responsable seleccionado no existe o está inactivo",
                422,
            )
        owner_name = responsible.full_name

    equipment_id = uuid.uuid4()
    source_marker = f"NATIVE_SIG:{equipment_id}"
    equipment = Equipment(
        id=equipment_id,
        project_id=project_id,
        ownership_type=payload.ownership_type,
        responsible_advisor_id=responsible_advisor_id,
        responsible_advisor=responsible,
        owner_name=owner_name,
        equipment_name=payload.equipment_name.strip(),
        brand=_optional_text(payload.brand),
        model=_optional_text(payload.model),
        serial_number=serial_number,
        calibration_provider=_optional_text(payload.calibration_provider),
        calibration_service=_optional_text(payload.calibration_service),
        certificate_number=_optional_text(payload.certificate_number),
        calibration_date=payload.calibration_date,
        next_calibration_date=payload.next_calibration_date,
        source_sheet=source_marker,
        source_row=1,
        source_fingerprint=sha256(source_marker.encode()).hexdigest(),
        is_active=payload.is_active,
    )
    db.add(equipment)
    try:
        db.flush()
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="equipment",
                entity_id=equipment.id,
                action="EQUIPMENT_CREATED",
                reason="Alta manual en el inventario",
                changes={
                    "ownership_type": payload.ownership_type,
                    "serial_number": serial_number,
                },
                request_id=getattr(request.state, "request_id", None),
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(
            "EQUIPMENT_CREATE_CONFLICT",
            "No fue posible registrar el equipo porque existe un conflicto",
            409,
        ) from None
    equipment = _equipment_or_404(db, project_id, equipment.id)
    return _response(equipment, datetime.now(BOGOTA).date())


@router.patch("/{equipment_id}", response_model=EquipmentResponse)
def update_equipment(
    equipment_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: EquipmentUpdateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> EquipmentResponse:
    require_project_permission(db, user, project_id, "equipment.manage")
    equipment = _equipment_or_404(db, project_id, equipment_id)
    if payload.expected_version != equipment.version:
        raise AppError("VERSION_CONFLICT", "El equipo fue modificado por otro usuario", 409)
    fields = payload.model_fields_set - {"expected_version"}
    if not fields:
        return _response(equipment, datetime.now(BOGOTA).date())

    for field in ("ownership_type", "is_active"):
        if field in fields and getattr(payload, field) is None:
            raise AppError(
                "REQUIRED_FIELD",
                "La custodia y la actividad no admiten null",
                422,
                {"fields": [{"location": ["body", field], "message": "No admite null"}]},
            )

    final_ownership = equipment.ownership_type
    if "ownership_type" in fields:
        assert payload.ownership_type is not None
        final_ownership = payload.ownership_type
    final_advisor_id = (
        payload.responsible_advisor_id
        if "responsible_advisor_id" in fields
        else equipment.responsible_advisor_id
    )
    responsible: AdvisorProfile | None = None
    final_owner_name = equipment.owner_name
    if final_ownership == "OCA":
        if "responsible_advisor_id" in fields and payload.responsible_advisor_id is not None:
            raise AppError(
                "INVALID_EQUIPMENT_CUSTODY",
                "Un equipo ubicado en OCA no puede conservar un higienista responsable",
                422,
            )
        final_advisor_id = None
        if "owner_name" in fields:
            final_owner_name = _optional_text(payload.owner_name)
        elif equipment.ownership_type != "OCA":
            final_owner_name = None
    else:
        if final_advisor_id is None:
            raise AppError(
                "RESPONSIBLE_ADVISOR_REQUIRED",
                "Seleccione el higienista responsable del equipo",
                422,
                {
                    "fields": [
                        {
                            "location": ["body", "responsible_advisor_id"],
                            "message": "Es obligatorio para la custodia con higienista",
                        }
                    ]
                },
            )
        responsible = db.scalar(
            select(AdvisorProfile).where(
                AdvisorProfile.id == final_advisor_id,
                AdvisorProfile.project_id == project_id,
                AdvisorProfile.is_active.is_(True),
            )
        )
        if responsible is None:
            raise AppError(
                "RESPONSIBLE_ADVISOR_NOT_FOUND",
                "El higienista responsable no existe o está inactivo",
                422,
            )
        final_owner_name = responsible.full_name

    for field in ("equipment_name", "serial_number"):
        if field in fields and getattr(payload, field) is None:
            raise AppError(
                "REQUIRED_FIELD",
                "El nombre y el serial del equipo no se pueden limpiar",
                422,
                {"fields": [{"location": ["body", field], "message": "No admite null"}]},
            )

    equipment.ownership_type = final_ownership
    equipment.responsible_advisor_id = final_advisor_id
    equipment.responsible_advisor = responsible
    equipment.owner_name = final_owner_name
    for field in ("equipment_name", "serial_number"):
        if field in fields:
            value = getattr(payload, field)
            assert value is not None
            setattr(equipment, field, value.strip())
    for field in (
        "brand",
        "model",
        "calibration_provider",
        "calibration_service",
        "certificate_number",
    ):
        if field in fields:
            setattr(equipment, field, _optional_text(getattr(payload, field)))
    for field in ("calibration_date", "next_calibration_date"):
        if field in fields:
            setattr(equipment, field, getattr(payload, field))
    if "is_active" in fields and payload.is_active is not None:
        equipment.is_active = payload.is_active

    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user.id,
            entity_type="equipment",
            entity_id=equipment.id,
            action="EQUIPMENT_UPDATED",
            reason="Actualización controlada del inventario",
            changes={"fields": sorted(fields)},
            request_id=getattr(request.state, "request_id", None),
        )
    )
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise AppError(
            "VERSION_CONFLICT", "El equipo fue modificado por otro usuario", 409
        ) from None
    equipment = _equipment_or_404(db, project_id, equipment_id)
    return _response(equipment, datetime.now(BOGOTA).date())
