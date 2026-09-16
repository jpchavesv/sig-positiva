from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import AppError
from app.core.security import create_access_token, verify_password
from app.models import ProjectMembership, Role, User
from app.schemas import LoginRequest, LoginResponse, ProjectSummary, UserSummary

router = APIRouter(prefix="/auth", tags=["autenticación"])


def response_for_user(db: DbSession, user: User) -> LoginResponse:
    memberships = db.scalars(
        select(ProjectMembership)
        .options(
            selectinload(ProjectMembership.project),
            selectinload(ProjectMembership.role).selectinload(Role.permissions),
        )
        .where(ProjectMembership.user_id == user.id)
    ).all()
    return LoginResponse(
        access_token=create_access_token(user.id),
        user=UserSummary.model_validate(user),
        projects=[
            ProjectSummary(
                id=item.project.id,
                code=item.project.code,
                name=item.project.name,
                role_code=item.role.code,
                permission_codes=sorted(permission.code for permission in item.role.permissions),
            )
            for item in memberships
        ],
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: DbSession) -> LoginResponse:
    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Correo o contraseña incorrectos", 401)
    if not user.is_active:
        raise AppError("INACTIVE_USER", "El usuario no está habilitado", 403)
    return response_for_user(db, user)


@router.get("/me", response_model=LoginResponse)
def me(db: DbSession, user: CurrentUser) -> LoginResponse:
    return response_for_user(db, user)
