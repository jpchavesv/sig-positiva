from __future__ import annotations

from datetime import date

from app.modules.equipment.service import (
    calibration_alert,
    calibration_status,
    parse_equipment_workbook,
)
from tests.workbook_factory import synthetic_equipment_workbook


def test_equipment_workbook_reads_oca_and_freelance_sheets() -> None:
    rows, skipped = parse_equipment_workbook(synthetic_equipment_workbook())

    assert skipped == 0
    assert len(rows) == 2
    assert {row.ownership_type for row in rows} == {"OCA", "FREELANCE"}
    assert rows[0].calibration_date == date(2026, 1, 15)
    assert rows[0].next_calibration_date == date(2027, 1, 15)
    assert rows[1].owner_name == "Responsable sintético"


def test_calibration_alert_uses_two_month_one_month_and_week_windows() -> None:
    today = date(2026, 1, 31)

    assert calibration_alert(date(2026, 4, 1), today).level == "CURRENT"
    assert calibration_alert(date(2026, 3, 31), today).level == "TWO_MONTHS"
    assert calibration_alert(date(2026, 2, 28), today).level == "ONE_MONTH"
    assert calibration_alert(date(2026, 2, 7), today).level == "ONE_WEEK"
    assert calibration_alert(date(2026, 1, 30), today).level == "OVERDUE"
    assert calibration_alert(None, today).level == "NO_DATE"


def test_calibration_status_is_independent_from_operational_activity() -> None:
    today = date(2026, 1, 31)
    assert calibration_status(date(2026, 1, 30), today) == "EXPIRED"
    assert calibration_status(date(2026, 1, 31), today) == "VALID"
    assert calibration_status(date(2026, 2, 1), today) == "VALID"
    assert calibration_status(None, today) == "UNKNOWN"
