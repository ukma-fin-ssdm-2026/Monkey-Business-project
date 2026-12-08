"""Інструмент: GitHub Copilot
Застосування: Адмінські GET/PUT-ендпоінти глобального шаблону етапів (FR-024).
Верифікація: У Swagger UI звірив приклади GET/PUT із відповідями API,
перевірив 401/403/422 та помилку дубльованої назви етапу.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from ..auth import require_roles
from ..db import Repos
from ..domain import DefaultStage, User
from ..errors import auth_error_responses
from ..schemas import (
    DefaultStageInput,
    DefaultStageOut,
    DefaultStageReplace,
    UserRole,
)

router = APIRouter(prefix="/admin/default-stages", tags=["Admin"])

AdminUser = Annotated[User, Depends(require_roles(UserRole.admin))]


@router.get(
    "",
    response_model=list[DefaultStageOut],
    status_code=status.HTTP_200_OK,
    summary="Список стандартних етапів",
    description=(
        "Повертає впорядкований глобальний набір етапів, який копіюється на "
        "дошки нових кандидатів (FR-024). Доступно лише адміністратору."
    ),
    responses={
        **auth_error_responses(
            unauthorized="Потрібен Bearer-токен",
            unauthorized_description="Потрібна автентифікація",
            forbidden="Перегляд стандартних етапів доступний лише адміністратору",
        ),
        200: {
            "content": {
                "application/json": {
                    "examples": {
                        "default_stages": {
                            "summary": "Поточний набір стандартних етапів",
                            "value": [
                                {
                                    "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                                    "name": "Відгук",
                                    "order_index": 0,
                                },
                                {
                                    "id": "a2b3c4d5-e6f7-4890-a123-4567890abcde",
                                    "name": "Скринінг",
                                    "order_index": 1,
                                },
                            ],
                        }
                    }
                }
            }
        },
    },
)
def list_default_stages(admin: AdminUser, repos: Repos) -> list[DefaultStageOut]:
    if repos.default_stages is None:
        return []
    return [
        DefaultStageOut.model_validate(stage) for stage in repos.default_stages.list()
    ]


@router.put(
    "",
    response_model=list[DefaultStageOut],
    status_code=status.HTTP_200_OK,
    summary="Заміна стандартних етапів",
    description=(
        "Повністю замінює глобальний набір етапів для нових дошок (FR-024). "
        "Порядок визначає `order_index`; назви мають бути непорожніми та "
        "унікальними. Існуючі дошки не змінюються."
    ),
    responses={
        **auth_error_responses(
            unauthorized="Потрібен Bearer-токен",
            unauthorized_description="Потрібна автентифікація",
            forbidden="Змінювати стандартні етапи може лише адміністратор",
        ),
        200: {
            "content": {
                "application/json": {
                    "examples": {
                        "replaced_stages": {
                            "summary": "Збережений набір стандартних етапів",
                            "value": [
                                {
                                    "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                                    "name": "Відгук",
                                    "order_index": 0,
                                },
                                {
                                    "id": "a2b3c4d5-e6f7-4890-a123-4567890abcde",
                                    "name": "Скринінг",
                                    "order_index": 1,
                                },
                            ],
                        }
                    }
                }
            }
        },
    },
)
def replace_default_stages(
    payload: DefaultStageReplace | list[DefaultStageInput],
    admin: AdminUser,
    repos: Repos,
) -> list[DefaultStageOut]:
    if repos.default_stages is None:
        return []
    items = payload.stages if isinstance(payload, DefaultStageReplace) else payload
    stages = [
        DefaultStage(name=item.name, order_index=item.order_index) for item in items
    ]
    replaced = repos.default_stages.replace(stages)
    return [DefaultStageOut.model_validate(stage) for stage in replaced]
