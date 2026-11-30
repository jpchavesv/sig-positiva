from __future__ import annotations

import calendar
import hashlib
import json
import unicodedata
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Equipment


@dataclass(frozen=True)
class EquipmentSourceRow:
    ownership_type: str
    owner_name: str | None
    equipment_name: str
    brand: str | None
    model: str | None
    serial_number: str
    calibration_provider: str | None
    laboratory: str | None
    calibration_service: str | None
    certificate_number: str | None
    calibration_date: date | None
    next_calibration_date: date | None
    source_sheet: str
    source_row: int
    source_fingerprint: str


@dataclass(frozen=True)
class EquipmentImportResult:
    total_rows: int
    created: int
    updated: int
    deactivated: int
    skipped: int


@dataclass(frozen=True)
class CalibrationAlert:
    level: str
    label: str
    days_until_due: int | None


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return " ".join(normalized.encode("ascii", "ignore").decode().upper().split())


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    cleaned = " ".join(str(value).strip().split())
    return cleaned or None


def _date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    for pattern in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(cleaned, pattern).date()
        except ValueError:
            continue
    return None


def _fingerprint(values: dict[str, Any]) -> str:
    serialized = json.dumps(values, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _latest_calibration(
    sheet: Any,
    row_number: int,
    groups: tuple[tuple[int, int, int, int], ...],
) -> tuple[str | None, str | None, str | None, date | None]:
    dated = []
    fallback = None
    for laboratory_col, service_col, certificate_col, date_col in groups:
        values = (
            _text(sheet.cell(row_number, laboratory_col).value),
            _text(sheet.cell(row_number, service_col).value),
            _text(sheet.cell(row_number, certificate_col).value),
            _date(sheet.cell(row_number, date_col).value),
        )
        if any(values):
            fallback = values
        if values[3] is not None:
            dated.append(values)
    if dated:
        dated.sort(key=lambda item: item[3] or date.min)
        return dated[-1]
    return fallback or (None, None, None, None)


def parse_equipment_workbook(content: bytes) -> tuple[list[EquipmentSourceRow], int]:
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    selected: list[tuple[Any, str]] = []
    for sheet in workbook.worksheets:
        normalized = _normalize(sheet.title)
        if "CALIBRACION EQUIPOS OCA" in normalized:
            selected.append((sheet, "OCA"))
        elif "CALIBRACION EQUIPOS FREELANCE" in normalized:
            selected.append((sheet, "FREELANCE"))
    ownership_types = {ownership for _, ownership in selected}
    if ownership_types != {"OCA", "FREELANCE"}:
        workbook.close()
        raise ValueError(
            "El archivo debe contener las hojas CALIBRACIÓN EQUIPOS OCA y "
            "CALIBRACIÓN EQUIPOS FREELANCES."
        )

    parsed: list[EquipmentSourceRow] = []
    skipped = 0
    for sheet, ownership_type in selected:
        freelance = ownership_type == "FREELANCE"
        equipment_col = 3 if freelance else 2
        serial_col = 6 if freelance else 5
        groups = ((7, 8, 9, 11), (13, 14, 15, 16)) if freelance else (
            (6, 7, 8, 9),
            (13, 14, 15, 18),
            (20, 21, 22, 23),
        )
        next_date_col = 12 if freelance else 25
        for row_number in range(5, sheet.max_row + 1):
            equipment_name = _text(sheet.cell(row_number, equipment_col).value)
            serial_number = _text(sheet.cell(row_number, serial_col).value)
            if equipment_name is None and serial_number is None:
                continue
            if equipment_name is None or serial_number is None:
                skipped += 1
                continue
            laboratory, service, certificate, calibration_date = _latest_calibration(
                sheet, row_number, groups
            )
            values = {
                "ownership_type": ownership_type,
                "owner_name": _text(sheet.cell(row_number, 2).value) if freelance else None,
                "equipment_name": equipment_name,
                "brand": _text(sheet.cell(row_number, 4 if freelance else 3).value),
                "model": _text(sheet.cell(row_number, 5 if freelance else 4).value),
                "serial_number": serial_number,
                "calibration_provider": laboratory,
                "laboratory": laboratory,
                "calibration_service": service,
                "certificate_number": certificate,
                "calibration_date": calibration_date,
                "next_calibration_date": _date(sheet.cell(row_number, next_date_col).value),
                "source_sheet": sheet.title,
                "source_row": row_number,
            }
            parsed.append(EquipmentSourceRow(**values, source_fingerprint=_fingerprint(values)))
    workbook.close()
    return parsed, skipped


def import_equipment_workbook(
    db: Session,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    content: bytes,
) -> EquipmentImportResult:
    rows, skipped = parse_equipment_workbook(content)
    sheets = {row.source_sheet for row in rows}
    existing = db.scalars(
        select(Equipment).where(
            Equipment.project_id == project_id,
            Equipment.source_sheet.in_(sheets),
        )
    ).all()
    by_source = {(item.source_sheet, item.source_row): item for item in existing}
    seen: set[tuple[str, int]] = set()
    created = 0
    updated = 0
    for row in rows:
        key = (row.source_sheet, row.source_row)
        seen.add(key)
        equipment = by_source.get(key)
        values = asdict(row)
        if equipment is None:
            db.add(Equipment(project_id=project_id, is_active=True, **values))
            created += 1
            continue
        if equipment.source_fingerprint == row.source_fingerprint and equipment.is_active:
            continue
        for field, value in values.items():
            setattr(equipment, field, value)
        if row.ownership_type == "OCA":
            equipment.responsible_advisor_id = None
        equipment.is_active = True
        updated += 1

    deactivated = 0
    for equipment in existing:
        if (equipment.source_sheet, equipment.source_row) not in seen and equipment.is_active:
            equipment.is_active = False
            deactivated += 1

    db.add(
        AuditEvent(
            project_id=project_id,
            user_id=user_id,
            entity_type="equipment_import",
            entity_id=project_id,
            action="EQUIPMENT_CATALOG_IMPORTED",
            reason="Base de equipos actualizada desde la fuente autorizada",
            changes={
                "created": created,
                "updated": updated,
                "deactivated": deactivated,
                "skipped": skipped,
                "total_rows": len(rows),
            },
        )
    )
    db.commit()
    return EquipmentImportResult(len(rows), created, updated, deactivated, skipped)


def add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def calibration_alert(due_date: date | None, today: date) -> CalibrationAlert:
    if due_date is None:
        return CalibrationAlert("NO_DATE", "Sin fecha próxima", None)
    days = (due_date - today).days
    if days < 0:
        return CalibrationAlert("OVERDUE", "Calibración vencida", days)
    if days <= 7:
        return CalibrationAlert("ONE_WEEK", "Vence en una semana", days)
    if due_date <= add_months(today, 1):
        return CalibrationAlert("ONE_MONTH", "Vence en un mes", days)
    if due_date <= add_months(today, 2):
        return CalibrationAlert("TWO_MONTHS", "Vence en dos meses", days)
    return CalibrationAlert("CURRENT", "Calibración vigente", days)


def calibration_status(due_date: date | None, today: date) -> str:
    if due_date is None:
        return "UNKNOWN"
    return "EXPIRED" if due_date < today else "VALID"
