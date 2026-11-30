from decimal import Decimal

from app.core.errors import AppError
from app.modules.imports.service import ImportService
from app.modules.workflow.service import allowed_transitions


def test_scheduled_has_expected_transitions() -> None:
    assert set(allowed_transitions("SCHEDULED")) == {
        "IN_EXECUTION",
        "EXECUTED",
        "EXECUTION_NOVELTY",
        "CANCELLATION_IN_PROGRESS",
    }


def test_unknown_state_has_no_transition() -> None:
    assert allowed_transitions("UNKNOWN") == []


def test_app_error_preserves_business_code() -> None:
    error = AppError("TEST", "Mensaje", 409, {"version": 2})
    assert (error.code, error.status_code, error.details) == ("TEST", 409, {"version": 2})


def test_unit_rate_is_derived_without_float_or_division_by_zero() -> None:
    assert ImportService._unit_rate(Decimal("300000"), Decimal("3")) == Decimal("100000.00")
    assert ImportService._unit_rate(Decimal("1"), Decimal("3")) == Decimal("0.33")
    assert ImportService._unit_rate(Decimal("10"), Decimal("0")) is None
