from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ActivityClosureCheck,
    ActivityProcedureTask,
    ClosureCriterionTemplate,
    ProcedureStepTemplate,
    ServiceActivity,
)
from app.procedure_blueprint import (
    CLOSURE_CRITERIA,
    PHASES,
    PROCEDURE_SOURCE,
    PROCEDURE_VERSION,
    requires_evidence,
)

DONE_STATUSES = {"COMPLETED", "NOT_APPLICABLE", "MIGRATED"}

COMPLETED_PHASE_BY_STAGE = {
    "RECEIVED": 0,
    "VALIDATION_PENDING": 0,
    "READY_TO_ASSIGN": 2,
    "ASSIGNMENT_IN_PROGRESS": 3,
    "SCHEDULED": 4,
    "IN_EXECUTION": 5,
    "EXECUTION_NOVELTY": 5,
    "ACTA_PENDING": 6,
    "REPORT_PENDING": 6,
    "INTERNAL_REVIEW": 6,
    "CORRECTION_PENDING": 7,
    "EXTERNAL_APPROVAL_PENDING": 7,
    "READY_TO_BILL": 9,
    "BILLED": 11,
    "CLOSED": 12,
}


def bootstrap_procedure(db: Session, project_id: uuid.UUID) -> None:
    existing = db.scalars(
        select(ProcedureStepTemplate).where(
            ProcedureStepTemplate.project_id == project_id,
            ProcedureStepTemplate.procedure_version == PROCEDURE_VERSION,
        )
    ).all()
    if not existing:
        sequence = 1
        for phase_order, phase in enumerate(PHASES, start=1):
            for legacy_step, action in phase.actions:
                db.add(
                    ProcedureStepTemplate(
                        project_id=project_id,
                        procedure_version=PROCEDURE_VERSION,
                        sequence=sequence,
                        phase_order=phase_order,
                        phase_code=phase.code,
                        phase_name=phase.name,
                        legacy_step_number=legacy_step,
                        action=action,
                        responsible_role=phase.responsible_role,
                        registration_location="SIG Positiva",
                        expected_result=f"{action} con trazabilidad completa en el SIG.",
                        acceptance_criteria=phase.acceptance_criteria,
                        novelty_action=(
                            "Bloquear o dejar pendiente el control, documentar la novedad y "
                            "escalarla al responsable dentro del SIG."
                        ),
                        evidence_required=requires_evidence(action),
                        source_trace=PROCEDURE_SOURCE,
                    )
                )
                sequence += 1
        db.flush()

    existing_criteria = db.scalars(
        select(ClosureCriterionTemplate).where(
            ClosureCriterionTemplate.project_id == project_id,
            ClosureCriterionTemplate.procedure_version == PROCEDURE_VERSION,
        )
    ).all()
    if not existing_criteria:
        for sequence, (name, validation, evidence, role) in enumerate(
            CLOSURE_CRITERIA, start=1
        ):
            db.add(
                ClosureCriterionTemplate(
                    project_id=project_id,
                    procedure_version=PROCEDURE_VERSION,
                    sequence=sequence,
                    name=name,
                    validation_required=validation,
                    minimum_evidence=evidence,
                    responsible_role=role,
                )
            )
        db.flush()

    for activity in db.scalars(
        select(ServiceActivity).where(
            ServiceActivity.project_id == project_id, ServiceActivity.workflow_stage != "DELETED"
        )
    ).all():
        instantiate_activity_controls(db, activity)
    db.commit()


def instantiate_activity_controls(db: Session, activity: ServiceActivity) -> None:
    existing_template_ids = set(
        db.scalars(
            select(ActivityProcedureTask.template_id).where(
                ActivityProcedureTask.activity_id == activity.id
            )
        ).all()
    )
    migrated_through = (
        COMPLETED_PHASE_BY_STAGE.get(activity.workflow_stage, 0)
        if activity.import_row_id is not None
        else 0
    )
    now = datetime.now(UTC)
    templates = db.scalars(
        select(ProcedureStepTemplate)
        .where(
            ProcedureStepTemplate.project_id == activity.project_id,
            ProcedureStepTemplate.procedure_version == PROCEDURE_VERSION,
            ProcedureStepTemplate.is_active.is_(True),
        )
        .order_by(ProcedureStepTemplate.sequence)
    ).all()
    for template in templates:
        if template.id in existing_template_ids:
            continue
        migrated = template.phase_order <= migrated_through
        db.add(
            ActivityProcedureTask(
                activity_id=activity.id,
                template_id=template.id,
                sequence=template.sequence,
                phase_order=template.phase_order,
                status="MIGRATED" if migrated else "PENDING",
                completion_note=(
                    "Etapa anterior reconstruida desde el estado de la migración histórica."
                    if migrated
                    else None
                ),
                completed_at=now if migrated else None,
            )
        )

    existing_criterion_ids = set(
        db.scalars(
            select(ActivityClosureCheck.criterion_id).where(
                ActivityClosureCheck.activity_id == activity.id
            )
        ).all()
    )
    criteria = db.scalars(
        select(ClosureCriterionTemplate)
        .where(
            ClosureCriterionTemplate.project_id == activity.project_id,
            ClosureCriterionTemplate.procedure_version == PROCEDURE_VERSION,
            ClosureCriterionTemplate.is_active.is_(True),
        )
        .order_by(ClosureCriterionTemplate.sequence)
    ).all()
    for criterion in criteria:
        if criterion.id not in existing_criterion_ids:
            db.add(
                ActivityClosureCheck(
                    activity_id=activity.id,
                    criterion_id=criterion.id,
                    sequence=criterion.sequence,
                )
            )


def incomplete_tasks_through_phase(
    db: Session, activity_id: uuid.UUID, phase_order: int
) -> list[ActivityProcedureTask]:
    return list(
        db.scalars(
            select(ActivityProcedureTask)
            .join(ActivityProcedureTask.template)
            .where(
                ActivityProcedureTask.activity_id == activity_id,
                ActivityProcedureTask.phase_order <= phase_order,
                ActivityProcedureTask.status.not_in(DONE_STATUSES),
                ProcedureStepTemplate.is_active.is_(True),
            )
        ).all()
    )


def incomplete_closure_checks(
    db: Session, activity_id: uuid.UUID
) -> list[ActivityClosureCheck]:
    return list(
        db.scalars(
            select(ActivityClosureCheck).where(
                ActivityClosureCheck.activity_id == activity_id,
                ActivityClosureCheck.status.not_in(DONE_STATUSES),
            )
        ).all()
    )
