from __future__ import annotations

import argparse
import getpass
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.bootstrap import bootstrap_master_data
from app.core.database import SessionLocal
from app.core.dependencies import require_project_permission
from app.core.security import hash_password
from app.models import (
    ActivityCatalogItem,
    ActivityReport,
    ActivityStatusHistory,
    AuditEvent,
    ClientCompany,
    ProjectMembership,
    ServiceActivity,
    Site,
    User,
)
from app.modules.equipment.service import import_equipment_workbook
from app.modules.reports.service import ensure_report


def create_admin(email: str, full_name: str) -> None:
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Contraseña (mínimo 12 caracteres): ")
    with SessionLocal() as db:
        _, project, role = bootstrap_master_data(db)
        normalized_email = email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            user = User(
                email=normalized_email,
                full_name=full_name.strip(),
                password_hash=hash_password(password),
            )
            db.add(user)
            db.flush()
        else:
            user.password_hash = hash_password(password)
            user.is_active = True
        membership = db.scalar(
            select(ProjectMembership).where(
                ProjectMembership.project_id == project.id,
                ProjectMembership.user_id == user.id,
            )
        )
        if membership is None:
            db.add(ProjectMembership(project_id=project.id, user_id=user.id, role_id=role.id))
        db.commit()
        print(f"Administrador habilitado para el proyecto {project.code}: {normalized_email}")


def seed_demo() -> None:
    with SessionLocal() as db:
        _, project, _ = bootstrap_master_data(db)
        if db.scalar(
            select(ServiceActivity.id).where(
                ServiceActivity.project_id == project.id,
                ServiceActivity.external_activity_id == "DEMO-ACT-001",
            )
        ):
            print("Los datos sintéticos ya existen.")
            return
        user = db.scalar(select(User).order_by(User.created_at))
        if user is None:
            raise SystemExit("Cree primero un administrador con create-admin.")
        company = ClientCompany(
            project_id=project.id, tax_id="900000000-0", legal_name="Empresa Demostración S.A.S."
        )
        db.add(company)
        db.flush()
        site = Site(company_id=company.id, city="Bogotá", municipality_legacy="Bogotá D.C.")
        catalog = ActivityCatalogItem(
            project_id=project.id,
            code="DEMO-HIG-001",
            description="Medición higiénica sintética",
            declared_minimum_points=Decimal("3"),
            written_minimum_points=Decimal("3"),
            review_status="DEMO",
        )
        db.add_all([site, catalog])
        db.flush()
        activity = ServiceActivity(
            project_id=project.id,
            company_id=company.id,
            site_id=site.id,
            catalog_item_id=catalog.id,
            external_activity_id="DEMO-ACT-001",
            legacy_ops="DEMO-OPS-001",
            workflow_stage="SCHEDULED",
            quality_status="READY",
            description_snapshot="Medición higiénica sintética",
            activity_code_snapshot=catalog.code,
            authorized_points=Decimal("3"),
            scheduled_date=date.today(),
            positive_income_snapshot=Decimal("300000"),
            oca_cost_snapshot=Decimal("150000"),
        )
        db.add(activity)
        db.flush()
        db.add_all(
            [
                ActivityStatusHistory(
                    activity_id=activity.id,
                    previous_status=None,
                    new_status="SCHEDULED",
                    changed_by_id=user.id,
                    reason="Semilla sintética",
                ),
                AuditEvent(
                    project_id=project.id,
                    user_id=user.id,
                    entity_type="service_activity",
                    entity_id=activity.id,
                    action="DEMO_SEEDED",
                    reason="Semilla sintética",
                    changes={},
                ),
            ]
        )
        db.commit()
        print(f"Actividad sintética creada: {activity.id}")


def import_equipment(file_path: str) -> None:
    source = Path(file_path)
    if not source.is_file():
        raise SystemExit("No se encontró el archivo de equipos indicado.")
    with SessionLocal() as db:
        _, project, _ = bootstrap_master_data(db)
        user = db.scalar(select(User).order_by(User.created_at))
        if user is None:
            raise SystemExit("Cree primero un administrador con create-admin.")
        try:
            result = import_equipment_workbook(db, project.id, user.id, source.read_bytes())
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        print(
            "Base de equipos actualizada: "
            f"{result.total_rows} filas válidas, {result.created} creadas, "
            f"{result.updated} actualizadas, {result.deactivated} inactivadas y "
            f"{result.skipped} omitidas."
        )


def sync_reports(actor_email: str) -> None:
    with SessionLocal() as db:
        _, project, _ = bootstrap_master_data(db)
        user = db.scalar(select(User).where(
            User.email == actor_email.strip().lower(), User.is_active.is_(True),
        ))
        if user is None:
            raise SystemExit("El usuario indicado no está habilitado.")
        require_project_permission(db, user, project.id, "report.manage")
        activities = db.scalars(select(ServiceActivity).outerjoin(ActivityReport).where(
            ServiceActivity.project_id == project.id, ServiceActivity.executed_points > 0,
            ServiceActivity.workflow_stage != "DELETED", ActivityReport.id.is_(None),
        )).all()
        for activity in activities:
            ensure_report(db, activity, user)
        db.commit()
        print(f"Seguimientos de informes creados: {len(activities)}. "
              "Fechas históricas conservadas.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Administración local de SIG Positiva")
    subparsers = parser.add_subparsers(dest="command", required=True)
    admin = subparsers.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", default="Administrador local")
    subparsers.add_parser("seed-demo")
    equipment = subparsers.add_parser("import-equipment")
    equipment.add_argument("--file", required=True)
    reports = subparsers.add_parser("sync-reports")
    reports.add_argument("--actor", required=True)
    arguments = parser.parse_args()
    if arguments.command == "create-admin":
        create_admin(arguments.email, arguments.name)
    elif arguments.command == "seed-demo":
        seed_demo()
    elif arguments.command == "sync-reports":
        sync_reports(arguments.actor)
    else:
        import_equipment(arguments.file)


if __name__ == "__main__":
    main()
