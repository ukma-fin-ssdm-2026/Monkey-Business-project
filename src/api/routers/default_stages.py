"""Інструмент: GitHub Copilot
Застосування: Адмінські GET/PUT-ендпоінти глобального шаблону етапів (FR-024).
Верифікація: Вручну зберіг етапи в адмінському інтерфейсі та перевірив їх
копіювання на дошку нового кандидата після реєстрації.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from ..auth import require_roles
from ..db import Repos
from ..domain import DefaultStage, User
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
