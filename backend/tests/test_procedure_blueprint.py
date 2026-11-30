from app.procedure_blueprint import CLOSURE_CRITERIA, PHASES, total_steps


def test_procedure_blueprint_is_complete_and_ordered() -> None:
    assert len(PHASES) == 12
    assert total_steps() == 94
    assert len(CLOSURE_CRITERIA) == 16
    assert [phase.code for phase in PHASES] == [
        "RECEPTION_VALIDATION",
        "INTERNAL_RECORDS",
        "ADVISOR_SELECTION",
        "SCHEDULING_ASSIGNMENT",
        "PRE_FOLLOW_UP",
        "EXECUTION",
        "REPORT_UPLOAD",
        "APPROVAL",
        "STATUS_CONTROL",
        "PAYABLES",
        "CUSTOMER_BILLING",
        "CLOSURE",
    ]
    assert {step for phase in PHASES for step, _ in phase.actions}.isdisjoint(
        {"56", "57", "60"}
    )
