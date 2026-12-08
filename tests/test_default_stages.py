# Інструмент: GitHub Copilot
# Застосування: Тести валідації назв стандартних етапів та операцій адміна (FR-024).
# Верифікація: Вручну перевірив редагування, додавання, видалення, порядок і
# збереження етапів, а також їх копіювання на дошку нового кандидата.

import pytest
from pydantic import ValidationError

from src.api.domain import DefaultStage, User
from src.api.errors import ForbiddenError
from src.api.main import app
from src.api.repositories.base import Repositories
from src.api.routers import default_stages as admin_router
from src.api.schemas import DefaultStageReplace, DefaultStageInput, UserRole


class InMemoryDefaultStageRepository:
    def __init__(self, stages=None):
        self.items = stages or []

    def list(self):
        return sorted(self.items, key=lambda stage: stage.order_index)

    def replace(self, stages):
        self.items = stages
        return sorted(stages, key=lambda stage: stage.order_index)


def test_default_stage_names_reject_blank_duplicate_and_long_names():
    with pytest.raises(ValidationError):
        DefaultStageInput(name="   ", order_index=0)
    with pytest.raises(ValidationError):
        DefaultStageInput(name="x" * 101, order_index=0)
    with pytest.raises(ValidationError):
        DefaultStageReplace(
            stages=[
                DefaultStageInput(name="Дубль", order_index=0),
                DefaultStageInput(name="Дубль", order_index=1),
            ]
        )


def test_admin_router_replaces_and_lists_defaults():
    repo = InMemoryDefaultStageRepository([DefaultStage(name="Відгук", order_index=0)])
    repos = Repositories(
        users=None,
        boards=None,
        stages=None,
        cards=None,
        links=None,
        notes=None,
        default_stages=repo,
    )
    admin = User(
        email="admin@example.com",
        password_hash="hash",  # pragma: allowlist secret
        role=UserRole.admin.value,
    )
    payload = DefaultStageReplace(
        stages=[
            DefaultStageInput(name="Скринінг", order_index=0),
            DefaultStageInput(name="Офер", order_index=1),
        ]
    )

    result = admin_router.replace_default_stages(payload, admin, repos)

    assert [stage.name for stage in result] == ["Скринінг", "Офер"]
    assert [
        stage.order_index for stage in admin_router.list_default_stages(admin, repos)
    ] == [0, 1]


def test_admin_router_rejects_candidate_directly_when_role_checked():
    candidate = User(
        email="candidate@example.com",
        password_hash="hash",  # pragma: allowlist secret
        role="candidate",
    )
    dependency = admin_router.require_roles(UserRole.admin)

    with pytest.raises(ForbiddenError):
        dependency(candidate)


def test_default_stages_openapi_documents_examples_and_shared_errors():
    openapi = app.openapi()
    get_stages = openapi["paths"]["/v1/admin/default-stages"]["get"]
    replace_stages = openapi["paths"]["/v1/admin/default-stages"]["put"]

    assert get_stages["summary"] == "Список стандартних етапів"
    assert get_stages["responses"]["200"]["content"]["application/json"]["examples"][
        "default_stages"
    ]
    assert get_stages["responses"]["401"]["description"] == "Потрібна автентифікація"
    assert "403" in get_stages["responses"]

    assert replace_stages["summary"] == "Заміна стандартних етапів"
    assert replace_stages["requestBody"]["content"]["application/json"]["schema"][
        "anyOf"
    ]
    assert replace_stages["responses"]["200"]["content"]["application/json"][
        "examples"
    ]["replaced_stages"]
    assert (
        replace_stages["responses"]["422"]["content"]["application/json"]["schema"][
            "$ref"
        ]
        == "#/components/schemas/ErrorResponse"
    )
