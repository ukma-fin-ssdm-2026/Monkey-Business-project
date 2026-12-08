"""
Інструмент: Copilot
Застосування: Адмінські ендпоінти FR-023 для перегляду списку користувачів,
блокування та розблокування облікових записів.
Верифікація: Увійшов як адміністратор, переглянув список, заблокував і
розблокував тестового користувача, перевірив його вхід і переглянув приклади
відповідей нових операцій у Swagger UI.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status

from ..auth import require_roles
from ..db import Repos
from ..domain import User
from ..errors import (
    ConflictError,
    NotFoundError,
    auth_error_responses,
    error_responses,
)
from ..schemas import (
    AdminUserOut,
    AdminUserListResponse,
    PaginationMeta,
    UserOut,
    UserRole,
    UserStatusUpdate,
)

router = APIRouter(prefix="/admin/users", tags=["Admin"])
AdminUser = Annotated[User, Depends(require_roles(UserRole.admin))]


def _admin_user_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get(
    "",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="Список користувачів",
    description=(
        "Повертає список користувачів із пагінацією за зсувом (FR-023). "
        "У відповіді є лише публічні дані: ідентифікатор, email, роль, "
        "статус облікового запису та дата створення. За замовчуванням — "
        "10 користувачів на сторінці, максимум — 100."
    ),
    responses={
        **auth_error_responses(
            unauthorized="Потрібен Bearer-токен",
            unauthorized_description="Потрібна автентифікація",
            forbidden="Перегляд списку доступний лише адміністратору",
        ),
        200: {
            "content": {
                "application/json": {
                    "examples": {
                        "user_page": {
                            "summary": "Перша сторінка користувачів",
                            "value": {
                                "items": [
                                    {
                                        "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                                        "email": "candidate@example.com",
                                        "role": "candidate",
                                        "is_active": True,
                                        "created_at": "2026-12-01T10:00:00Z",
                                    }
                                ],
                                "pagination": {
                                    "limit": 10,
                                    "offset": 0,
                                    "total": 25,
                                },
                            },
                        }
                    }
                }
            }
        },
    },
)
def list_users(
    admin: AdminUser,
    repos: Repos,
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
        description="Кількість користувачів на сторінці (макс. 100)",
        examples=[10],
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Зсув від початку списку",
        examples=[0],
    ),
) -> AdminUserListResponse:
    users, total = repos.users.list_users(limit=limit, offset=offset)
    return AdminUserListResponse(
        items=[_admin_user_out(user) for user in users],
        pagination=PaginationMeta(limit=limit, offset=offset, total=total),
    )


@router.patch(
    "/{user_id}",
    response_model=UserOut,
    status_code=status.HTTP_200_OK,
    summary="Блокування або розблокування користувача",
    description=(
        "Встановлює статус облікового запису (FR-023). "
        "`is_active: false` блокує користувача, `true` відновлює доступ. "
        "Адміністратор не може заблокувати власний обліковий запис."
    ),
    responses={
        **error_responses(
            "Користувача не знайдено",
            conflict="Адміністратор не може заблокувати власний обліковий запис",
        ),
        200: {
            "content": {
                "application/json": {
                    "examples": {
                        "blocked_user": {
                            "summary": "Обліковий запис заблоковано",
                            "value": {
                                "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                                "email": "candidate@example.com",
                                "role": "candidate",
                                "is_active": False,
                            },
                        }
                    }
                }
            }
        },
    },
)
def update_user_status(
    payload: UserStatusUpdate,
    admin: AdminUser,
    repos: Repos,
    user_id: Annotated[
        UUID,
        Path(
            description="Ідентифікатор користувача",
            examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
        ),
    ],
) -> UserOut:
    user = repos.users.get(user_id)
    if user is None:
        raise NotFoundError(f"Користувача {user_id} не знайдено")
    if user.id == admin.id and not payload.is_active:
        raise ConflictError("Адміністратор не може заблокувати власний обліковий запис")

    user.is_active = payload.is_active
    repos.users.save(user)
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
    )
