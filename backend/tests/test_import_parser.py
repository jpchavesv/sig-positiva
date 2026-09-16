from datetime import date
from decimal import Decimal

from app.core.clock import SystemClock
from app.modules.imports.parser import (
    LegacyWorkbookParser,
    normalize_header,
    parse_colombian_money,
    parse_date,
)
from tests.workbook_factory import synthetic_workbook


def test_normalizes_headers_with_accents_and_nonbreaking_spaces() -> None:
    assert normalize_header("  FECHA\u00a0DE programación ") == "FECHA DE PROGRAMACION"


def test_parses_colombian_money_variants_without_float() -> None:
    assert parse_colombian_money("$ 20.471.433") == Decimal("20471433")
    assert parse_colombian_money("$\u00a09.201.000") == Decimal("9201000")
    assert parse_colombian_money("1.234,50") == Decimal("1234.50")
    assert parse_colombian_money(None) is None


def test_dates_and_clock_are_timezone_aware() -> None:
    assert parse_date("11/09/2026") == date(2026, 9, 11)
    now = SystemClock().now()
    assert now.utcoffset() is not None and now.utcoffset().total_seconds() == 0


def test_parser_reads_column_a_outside_table_and_maps_status() -> None:
    parsed = LegacyWorkbookParser().parse(synthetic_workbook())
    assert len(parsed.rows) == 1
    assert parsed.rows[0].data["authorization_record"] == "AUT-DEMO-1"
    assert parsed.rows[0].data["workflow_stage"] == "SCHEDULED"
    assert parsed.summary()["points_total"] == Decimal("3")
    assert any(issue.code == "COLUMN_A_OUTSIDE_TABLE" for issue in parsed.global_issues)


def test_parser_detects_minimum_mismatch_and_broken_auxiliary_formula() -> None:
    parsed = LegacyWorkbookParser().parse(synthetic_workbook())
    codes = {issue.code for issue in parsed.issues}
    assert "CATALOG_MINIMUM_MISMATCH" in codes
    assert "AUXILIARY_REF_ERROR" in codes
    assert "ACTIVITY_BELOW_DECLARED_MINIMUM" not in codes
    assert parsed.catalog[0].written_minimum == Decimal("4")


def test_missing_noncritical_fields_require_review() -> None:
    parsed = LegacyWorkbookParser().parse(synthetic_workbook(include_missing_warnings=True))
    assert parsed.rows[0].quality_status == "NEEDS_REVIEW"
    assert not any(issue.severity == "ERROR" for issue in parsed.rows[0].issues)
