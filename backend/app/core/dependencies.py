from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.models import ProjectMembership, Role, User

bearer = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: DbSession,
) -> User:
    if credentials is None:
        raise AppError("AUTH_REQUIRED", "Debe iniciar sesión", 401)
    try:
        user_id = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError):
        raise AppError("INVALID_TOKEN", "La sesión no es válida o expiró", 401) from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError("INACTIVE_USER", "El usuario no está habilitado", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@dataclass(frozen=True)
class ProjectAccess:
    project_id: uuid.UUID
    permission_codes: frozenset[str]


def require_project_permission(
    db: Session, user: User, project_id: uuid.UUID, permission: str
) -> ProjectAccess:
    membership = db.scalar(
        select(ProjectMembership)
        .options(selectinload(ProjectMembership.role).selectinload(Role.permissions))
        .where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user.id,
        )
    )
    if membership is None:
        raise AppError("PROJECT_ACCESS_DENIED", "No tiene acceso a este proyecto", 403)
    codes = frozenset(item.code for item in membership.role.permissions)
    if permission not in codes:
        raise AppError("PERMISSION_DENIED", "No tiene permiso para esta acción", 403)
    return ProjectAccess(project_id, codes)
