from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import or_, select

from app.core.dependencies import CurrentUser, DbSession, require_project_permission
from app.models import Equipment
from app.modules.equipment.service import calibration_alert
from app.schemas import EquipmentNotificationSummary, EquipmentResponse

router = APIRouter(prefix="/equipment", tags=["equipos"])
BOGOTA = ZoneInfo("America/Bogota")


def _response(equipment: Equipment, today: date) -> EquipmentResponse:
    alert = calibration_alert(equipment.next_calibration_date, today)
    return EquipmentResponse(
        id=equipment.id,
        ownership_type=cast(Literal["OCA", "FREELANCE"], equipment.ownership_type),
        owner_name=equipment.owner_name,
        equipment_name=equipment.equipment_name,
        brand=equipment.brand,
        model=equipment.model,
        serial_number=equipment.serial_number,
        laboratory=equipment.laboratory,
        calibration_service=equipment.calibration_service,
        certificate_number=equipment.certificate_number,
        calibration_date=equipment.calibration_date,
        next_calibration_date=equipment.next_calibration_date,
        alert_level=alert.level,
        alert_label=alert.label,
        days_until_due=alert.days_until_due,
        is_active=equipment.is_active,
    )


@router.get("", response_model=list[EquipmentResponse])
def list_equipment(
    project_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    ownership_type: Literal["OCA", "FREELANCE"] | None = None,
    search: str | None = None,
) -> list[EquipmentResponse]:
    require_project_permission(db, user, project_id, "equipment.read")
    query = select(Equipment).where(
        Equipment.project_id == project_id,
        Equipment.is_active.is_(True),
    )
    if ownership_type:
        query = query.where(Equipment.ownership_type == ownership_type)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Equipment.equipment_name.ilike(term),
                Equipment.brand.ilike(term),
                Equipment.model.ilike(term),
                Equipment.serial_number.ilike(term),
                Equipment.owner_name.ilike(term),
            )
        )
    items = db.scalars(
        query.order_by(Equipment.next_calibration_date.asc().nulls_last(), Equipment.equipment_name)
    ).all()
    today = datetime.now(BOGOTA).date()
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
