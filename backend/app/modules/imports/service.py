from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.storage import DocumentStorage, sha256
from app.models import (
    ActivityCatalogItem,
    ActivityStatusHistory,
    AuditEvent,
    AuthorizationOrder,
    ClientCompany,
    Contact,
    Deadline,
    ImportBatch,
    ImportIssue,
    ImportRow,
    LegacyStatusMapping,
    ServiceActivity,
    Site,
    TariffVersion,
    User,
)
from app.modules.imports.parser import (
    LegacyWorkbookParser,
    ParsedWorkbook,
    normalize_header,
    serialize_cell,
)
from app.modules.procedure.service import instantiate_activity_controls
from app.schemas import ImportConfirmResponse, ImportIssueResponse, ImportPreviewResponse


def json_safe(data: dict[str, object]) -> dict[str, object]:
    return {key: serialize_cell(value) for key, value in data.items()}


class ImportService:
    def __init__(
        self, storage: DocumentStorage, parser: LegacyWorkbookParser | None = None
    ) -> None:
        self.storage = storage
        self.parser = parser or LegacyWorkbookParser()

    def preview(
        self,
        db: Session,
        project_id: uuid.UUID,
        filename: str,
        content: bytes,
    ) -> ImportPreviewResponse:
        file_hash = sha256(content)
        existing = db.scalar(
            select(ImportBatch).where(
                ImportBatch.project_id == project_id, ImportBatch.file_hash == file_hash
            )
        )
        if existing is not None:
            return self._preview_response(db, existing, duplicate=True)

        try:
            parsed = self.parser.parse(content)
        except (ValueError, KeyError, OSError) as exc:
            raise AppError("INVALID_WORKBOOK", str(exc), 422) from exc
        self._apply_status_mappings(db, project_id, parsed)

        storage_key = f"imports/{project_id}/{file_hash}.xlsx"
        self.storage.save(storage_key, content)
        summary = parsed.summary()
        batch = ImportBatch(
            project_id=project_id,
            file_hash=file_hash,
            original_filename=filename,
            storage_key=storage_key,
            status="PREVIEWED",
            total_rows=cast(int, summary["total_rows"]),
            error_count=cast(int, summary["error_count"]),
            warning_count=cast(int, summary["warning_count"]),
        )
        db.add(batch)
        db.flush()

        persisted_rows: dict[int, ImportRow] = {}
        for row in parsed.rows:
            import_row = ImportRow(
                import_id=batch.id,
                sheet_name=parsed.sheet_name,
                source_row=row.row_number,
                provisional_key=f"{file_hash}:{parsed.sheet_name}:{row.row_number}",
                raw_data=row.raw_data,
                normalized_data=json_safe(row.data),
                quality_status=row.quality_status,
            )
            db.add(import_row)
            db.flush()
            persisted_rows[row.row_number] = import_row

        for issue in parsed.global_issues:
            db.add(
                ImportIssue(
                    import_id=batch.id,
                    severity=issue.severity,
                    code=issue.code,
                    message=issue.message,
                    sheet_name=issue.sheet_name,
                    cell_reference=issue.cell_reference,
                    original_header=issue.original_header,
                )
            )
        for row in parsed.rows:
            for issue in row.issues:
                db.add(
                    ImportIssue(
                        import_id=batch.id,
                        import_row_id=persisted_rows[row.row_number].id,
                        severity=issue.severity,
                        code=issue.code,
                        message=issue.message,
                        sheet_name=issue.sheet_name,
                        cell_reference=issue.cell_reference,
                        original_header=issue.original_header,
                    )
                )
        db.commit()
        return self._preview_response(db, batch, duplicate=False)

    def confirm(
        self, db: Session, import_id: uuid.UUID, project_id: uuid.UUID, user: User
    ) -> ImportConfirmResponse:
        batch = db.scalar(
            select(ImportBatch)
            .where(ImportBatch.id == import_id, ImportBatch.project_id == project_id)
            .with_for_update()
        )
        if batch is None:
            raise AppError("IMPORT_NOT_FOUND", "No existe la previsualización", 404)
        if batch.status == "CONFIRMED":
            count = db.scalar(
                select(func.count(ServiceActivity.id)).where(
                    ServiceActivity.import_row_id.in_(
                        select(ImportRow.id).where(ImportRow.import_id == batch.id)
                    )
                )
            )
            return ImportConfirmResponse(
                import_id=batch.id,
                status=batch.status,
                created_activities=int(count or 0),
                skipped_rows=0,
                duplicate=True,
            )

        try:
            parsed = self.parser.parse(self.storage.read(batch.storage_key))
        except (ValueError, KeyError, OSError) as exc:
            raise AppError("STORED_WORKBOOK_INVALID", str(exc), 422) from exc
        self._apply_status_mappings(db, project_id, parsed)

        catalog = self._upsert_catalog(db, project_id, batch.id, parsed)
        import_rows = {
            row.source_row: row
            for row in db.scalars(select(ImportRow).where(ImportRow.import_id == batch.id)).all()
        }
        created = 0
        skipped = 0
        for parsed_row in parsed.rows:
            import_row = import_rows[parsed_row.row_number]
            if import_row.quality_status == "BLOCKED":
                skipped += 1
                continue
            if db.scalar(
                select(ServiceActivity.id).where(ServiceActivity.import_row_id == import_row.id)
            ):
                continue
            self._create_activity(db, project_id, user, batch, import_row, parsed_row.data, catalog)
            created += 1

        batch.status = "CONFIRMED"
        batch.confirmed_at = datetime.now(UTC)
        batch.confirmed_by_id = user.id
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="import",
                entity_id=batch.id,
                action="IMPORT_CONFIRMED",
                reason="Confirmación de lote previsualizado",
                changes={"created_activities": created, "skipped_rows": skipped},
            )
        )
        db.commit()
        return ImportConfirmResponse(
            import_id=batch.id,
            status=batch.status,
            created_activities=created,
            skipped_rows=skipped,
            duplicate=False,
        )

    def _preview_response(
        self, db: Session, batch: ImportBatch, duplicate: bool
    ) -> ImportPreviewResponse:
        rows = db.scalars(
            select(ImportRow).where(ImportRow.import_id == batch.id).order_by(ImportRow.source_row)
        ).all()
        issues = db.scalars(
            select(ImportIssue)
            .where(ImportIssue.import_id == batch.id)
            .order_by(ImportIssue.severity, ImportIssue.cell_reference)
            .limit(300)
        ).all()
        usable = [row for row in rows if row.quality_status != "BLOCKED"]
        mapped = Counter(
            str(row.normalized_data.get("workflow_stage") or "UNMAPPED") for row in usable
        )

        def decimal_sum(field: str) -> Decimal:
            return sum(
                (
                    Decimal(str(row.normalized_data[field]))
                    if row.normalized_data.get(field)
                    else Decimal(0)
                    for row in usable
                ),
                start=Decimal(0),
            )

        return ImportPreviewResponse(
            import_id=batch.id,
            file_hash=batch.file_hash,
            filename=batch.original_filename,
            status=batch.status,
            duplicate=duplicate,
            total_rows=len(rows),
            ready_rows=sum(row.quality_status == "READY" for row in rows),
            review_rows=sum(row.quality_status == "NEEDS_REVIEW" for row in rows),
            blocked_rows=sum(row.quality_status == "BLOCKED" for row in rows),
            error_count=batch.error_count,
            warning_count=batch.warning_count,
            distinct_tax_ids=len(
                {
                    str(row.normalized_data.get("tax_id"))
                    for row in usable
                    if row.normalized_data.get("tax_id")
                }
            ),
            distinct_activity_codes=len(
                {
                    str(row.normalized_data.get("activity_code"))
                    for row in usable
                    if row.normalized_data.get("activity_code")
                }
            ),
            points_total=decimal_sum("authorized_points"),
            positive_income_total=decimal_sum("positive_income_snapshot"),
            oca_cost_total=decimal_sum("oca_cost_snapshot"),
            mapped_statuses=dict(mapped),
            issues=[ImportIssueResponse.model_validate(issue) for issue in issues],
        )

    def _upsert_catalog(
        self, db: Session, project_id: uuid.UUID, import_id: uuid.UUID, parsed: ParsedWorkbook
    ) -> dict[str, ActivityCatalogItem]:
        result: dict[str, ActivityCatalogItem] = {}
        for item in parsed.catalog:
            model = db.scalar(
                select(ActivityCatalogItem).where(
                    ActivityCatalogItem.project_id == project_id,
                    ActivityCatalogItem.code == item.code,
                )
            )
            if model is None:
                model = ActivityCatalogItem(
                    project_id=project_id,
                    code=item.code,
                    description=item.description,
                    declared_minimum_points=item.declared_minimum,
                    written_minimum_points=item.written_minimum,
                    review_status="PROVISIONAL",
                )
                db.add(model)
                db.flush()
            result[item.code] = model
            for scenario, rate in (
                ("CUSTOMER", item.positive_unit_rate),
                ("WITHOUT_OWN_EQUIPMENT", item.advisor_without_equipment_rate),
                ("WITH_OWN_EQUIPMENT", item.advisor_with_equipment_rate),
            ):
                existing = db.scalar(
                    select(TariffVersion).where(
                        TariffVersion.catalog_item_id == model.id,
                        TariffVersion.version == 1,
                        TariffVersion.scenario == scenario,
                    )
                )
                if existing is None:
                    db.add(
                        TariffVersion(
                            catalog_item_id=model.id,
                            version=1,
                            scenario=scenario,
                            unit_rate=rate,
                            status="PROVISIONAL",
                            source_import_id=import_id,
                        )
                    )
        return result

    @staticmethod
    def _apply_status_mappings(db: Session, project_id: uuid.UUID, parsed: ParsedWorkbook) -> None:
        mappings = {
            normalize_header(mapping.legacy_value): mapping
            for mapping in db.scalars(
                select(LegacyStatusMapping).where(
                    LegacyStatusMapping.project_id == project_id,
                    LegacyStatusMapping.is_active.is_(True),
                )
            ).all()
        }
        for row in parsed.rows:
            mapping = mappings.get(normalize_header(row.data.get("legacy_status_raw")))
            if mapping is None:
                continue
            row.data["workflow_stage"] = mapping.workflow_stage
            if mapping.substatus_field and mapping.substatus_value:
                row.data[mapping.substatus_field] = mapping.substatus_value
            row.issues = [
                issue
                for issue in row.issues
                if issue.code not in {"LEGACY_STATUS_MAPPING_PENDING", "UNKNOWN_LEGACY_STATUS"}
            ]

    def _create_activity(
        self,
        db: Session,
        project_id: uuid.UUID,
        user: User,
        batch: ImportBatch,
        import_row: ImportRow,
        data: dict[str, object],
        catalog: dict[str, ActivityCatalogItem],
    ) -> ServiceActivity:
        company = db.scalar(
            select(ClientCompany).where(
                ClientCompany.project_id == project_id,
                ClientCompany.tax_id == str(data["tax_id"]),
            )
        )
        if company is None:
            company = ClientCompany(
                project_id=project_id,
                tax_id=str(data["tax_id"]),
                legal_name=str(data["company_name"]),
            )
            db.add(company)
            db.flush()

        site = db.scalar(
            select(Site).where(
                Site.company_id == company.id,
                Site.city == self._text(data.get("city")),
                Site.municipality_legacy == self._text(data.get("municipality_legacy")),
                Site.branch_legacy == self._text(data.get("branch_legacy")),
            )
        )
        if site is None:
            site = Site(
                company_id=company.id,
                city=self._text(data.get("city")),
                municipality_legacy=self._text(data.get("municipality_legacy")),
                branch_legacy=self._text(data.get("branch_legacy")),
            )
            db.add(site)
            db.flush()

        self._ensure_contact(
            db,
            company.id,
            "EIS",
            data.get("eis_name"),
            data.get("eis_phone"),
            data.get("eis_email"),
        )
        self._ensure_contact(
            db,
            company.id,
            "COMPANY",
            data.get("company_contact_name"),
            data.get("company_contact_phone"),
            None,
        )

        order = None
        legacy_ops = self._text(data.get("legacy_ops"))
        if legacy_ops:
            order = db.scalar(
                select(AuthorizationOrder).where(
                    AuthorizationOrder.project_id == project_id,
                    AuthorizationOrder.legacy_ops == legacy_ops,
                )
            )
            if order is None:
                order = AuthorizationOrder(
                    project_id=project_id,
                    authorization_record=self._text(data.get("authorization_record")),
                    legacy_ops=legacy_ops,
                    authorization_date=self._date(data.get("authorization_date")),
                    source="HISTORICAL_MIGRATION",
                )
                db.add(order)
                db.flush()

        activity_code = str(data["activity_code"])
        catalog_item = catalog.get(activity_code)
        points = self._decimal(data.get("authorized_points"))
        positive_total = self._decimal(data.get("positive_income_snapshot"))
        oca_total = self._decimal(data.get("oca_cost_snapshot"))
        positive_rate = self._unit_rate(positive_total, points)
        oca_rate = self._unit_rate(oca_total, points)
        activity = ServiceActivity(
            project_id=project_id,
            authorization_order_id=order.id if order else None,
            company_id=company.id,
            site_id=site.id,
            catalog_item_id=catalog_item.id if catalog_item else None,
            import_row_id=import_row.id,
            external_activity_number=self._text(data.get("external_activity_number")),
            external_activity_id=self._text(data.get("external_activity_id")),
            legacy_ops=legacy_ops,
            legacy_status_raw=self._text(data.get("legacy_status_raw")),
            secondary_legacy_status=self._text(data.get("secondary_legacy_status")),
            workflow_stage=str(data.get("workflow_stage") or "VALIDATION_PENDING"),
            validation_status=self._text(data.get("validation_status")),
            assignment_status=self._text(data.get("assignment_status")),
            execution_status=self._text(data.get("execution_status")),
            act_status=self._text(data.get("act_status")),
            report_status=self._text(data.get("report_status")),
            approval_status=self._text(data.get("approval_status")),
            payables_status=self._text(data.get("payables_status")),
            billing_status=self._text(data.get("billing_status")),
            closure_status=self._text(data.get("closure_status")),
            quality_status=import_row.quality_status,
            description_snapshot=self._text(data.get("activity_description")),
            activity_code_snapshot=activity_code,
            authorized_points=points,
            scheduled_date=self._date(data.get("scheduled_date")),
            scheduled_time_legacy=self._text(data.get("scheduled_time_legacy")),
            advisor_legacy=self._text(data.get("advisor_legacy")),
            eis_legacy=self._text(data.get("eis_name")),
            equipment_source_legacy=self._text(data.get("equipment_source_legacy")),
            positive_income_snapshot=positive_total,
            oca_cost_snapshot=oca_total,
            positive_unit_rate_snapshot=positive_rate,
            oca_unit_rate_snapshot=oca_rate,
            rate_snapshot_source=(
                "DERIVED_FROM_LEGACY_TOTAL_DIVIDED_BY_POINTS"
                if positive_rate is not None or oca_rate is not None
                else None
            ),
            legacy_upload_deadline=self._date(data.get("legacy_upload_deadline")),
            legacy_notes=self._text(data.get("legacy_notes")),
            source_sheet=import_row.sheet_name,
            source_row=import_row.source_row,
        )
        db.add(activity)
        db.flush()
        instantiate_activity_controls(db, activity)
        db.add(
            ActivityStatusHistory(
                activity_id=activity.id,
                previous_status=None,
                new_status=activity.workflow_stage,
                changed_by_id=user.id,
                reason=f"Importación confirmada {batch.id}",
            )
        )
        if activity.legacy_upload_deadline:
            db.add(
                Deadline(
                    activity_id=activity.id,
                    deadline_type="REPORT_UPLOAD",
                    due_date=activity.legacy_upload_deadline,
                    status="NO_APPROVED_RULE",
                    is_legacy_snapshot=True,
                )
            )
        db.add(
            AuditEvent(
                project_id=project_id,
                user_id=user.id,
                entity_type="service_activity",
                entity_id=activity.id,
                action="ACTIVITY_IMPORTED",
                reason="Creación desde lote confirmado",
                changes={
                    "import_id": str(batch.id),
                    "source_sheet": import_row.sheet_name,
                    "source_row": import_row.source_row,
                    "workflow_stage": activity.workflow_stage,
                },
            )
        )
        return activity

    @staticmethod
    def _ensure_contact(
        db: Session,
        company_id: uuid.UUID,
        contact_type: str,
        name: object,
        phone: object,
        email: object,
    ) -> None:
        text_name = ImportService._text(name)
        text_phone = ImportService._text(phone)
        text_email = ImportService._text(email)
        if not any((text_name, text_phone, text_email)):
            return
        existing = db.scalar(
            select(Contact.id).where(
                Contact.company_id == company_id,
                Contact.contact_type == contact_type,
                Contact.name == text_name,
                Contact.phone == text_phone,
                Contact.email == text_email,
            )
        )
        if existing is None:
            db.add(
                Contact(
                    company_id=company_id,
                    contact_type=contact_type,
                    name=text_name,
                    phone=text_phone,
                    email=text_email,
                )
            )

    @staticmethod
    def _text(value: object) -> str | None:
        return None if value in (None, "") else str(value).strip()

    @staticmethod
    def _decimal(value: object) -> Decimal | None:
        return None if value in (None, "") else Decimal(str(value))

    @staticmethod
    def _unit_rate(total: Decimal | None, points: Decimal | None) -> Decimal | None:
        if total is None or points is None or points <= 0:
            return None
        return (total / points).quantize(Decimal("0.01"))

    @staticmethod
    def _date(value: object) -> date | None:
        if value in (None, ""):
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return datetime.fromisoformat(str(value)).date()
