"""
Інструмент: Claude
Застосування: Створення Pydantic-схем для валідації вхідних даних,
генерації OpenAPI моделей та стандартизації повідомлень про помилки.
Верифікація: Усі типи даних та обмеження (Field) перевірені вручну на
відповідність вимогам проєкту, узгоджено командою.
Використання ШІ: Copilot — додано схеми безпечної відповіді списку адмінів та
запиту для зміни статусу облікового запису (FR-023).
Верифікація: У Swagger UI перевірив поля списку й відповіді зміни статусу:
пагінацію, email/роль/статус та відсутність пароля чи його хешу.

Pydantic-схеми API.

Джерело вимог: requirements.md (FR-006–FR-010), data-model.md (сутності `cards`,
`card_links`). Структура помилок — за довідником курсу "Узгоджена структура
помилок" (код + повідомлення + деталі полів + request_id + посилання на docs).

Використання ШІ: GitHub Copilot — додано схеми стандартних етапів і валідацію
порожніх, задовгих та дубльованих назв (FR-024).
Верифікація: Вручну змінив, додав, видалив і переставив етапи в інтерфейсі,
зберіг набір і перевірив його на дошці нового кандидата.

Використання ШІ: GitHub Copilot — додано схеми періоду запиту й відповіді
аналітики з описом статусів, етапів і відсотка конверсії (FR-019–FR-021).
Верифікація: У Swagger UI звірив поля та типи схеми AnalyticsOut із фактичною
відповіддю для періоду з картками на кількох етапах.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

# --------------------------------------------------------------------------- #
# Спільні схеми (помилки, пагінація)
# --------------------------------------------------------------------------- #


class ErrorDetail(BaseModel):
    field: str = Field(..., description="Назва поля, яке не пройшло валідацію")
    message: str = Field(..., description="Людиночитане пояснення, що саме не так")
    provided_value: Optional[str] = Field(
        default=None, description="Значення, яке надіслав клієнт (якщо доречно)"
    )


class ErrorBody(BaseModel):
    code: str = Field(
        ..., examples=["VALIDATION_ERROR"], description="Машиночитаний код помилки"
    )
    message: str = Field(..., description="Людиночитане повідомлення про помилку")
    details: list[ErrorDetail] = Field(
        default_factory=list, description="Деталі по кожному полю"
    )
    request_id: str = Field(..., description="Ідентифікатор запиту для пошуку в логах")
    documentation: Optional[str] = Field(
        default=None,
        description="Посилання на розділ документації з поясненням помилки",
    )


class ErrorResponse(BaseModel):
    """Єдиний каркас помилки для всіх кінцевих точок API."""

    error: ErrorBody = Field(..., description="Опис помилки")


class UserRole(str, Enum):
    candidate = "candidate"
    mentor = "mentor"
    admin = "admin"


class RegisterRequest(BaseModel):
    email: EmailStr = Field(..., examples=["candidate@example.com"])
    password: str = Field(
        ..., min_length=8, max_length=128, examples=["correct-horse-battery"]
    )
    role: UserRole = Field(default=UserRole.candidate, examples=["candidate"])


class LoginRequest(BaseModel):
    email: EmailStr = Field(..., examples=["candidate@example.com"])
    password: str = Field(
        ..., min_length=1, max_length=128, examples=["correct-horse-battery"]
    )


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    role: UserRole
    is_active: bool


class AdminUserOut(UserOut):
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool = Field(
        ...,
        description="Новий статус облікового запису: true — доступний, false — заблокований",
        examples=[False],
    )


class AdminUserListResponse(BaseModel):
    items: list[AdminUserOut]
    pagination: PaginationMeta


class TokenResponse(BaseModel):
    access_token: str = Field(..., description="JWT Bearer access token")
    token_type: str = Field(default="bearer", examples=["bearer"])
    expires_in: int = Field(..., ge=1, description="Token lifetime in seconds")
    user: UserOut


class BoardAccess(str, Enum):
    owner = "owner"
    mentor = "mentor"


class BoardOut(BaseModel):
    id: UUID = Field(
        ...,
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
        description="Ідентифікатор дошки (board_id для решти ендпоінтів)",
    )
    owner_id: UUID = Field(..., description="Кандидат, якому належить дошка")
    access: BoardAccess = Field(
        ...,
        description="owner — власна дошка, mentor — доступ за прийнятим запрошенням",
    )
    created_at: datetime = Field(..., description="Дата створення дошки")


class PaginationMeta(BaseModel):
    limit: int = Field(..., ge=1, le=100, description="Розмір сторінки (макс. 100)")
    offset: int = Field(..., ge=0, description="Зсув від початку списку")
    total: int = Field(..., ge=0, description="Загальна кількість елементів у ресурсі")


# --------------------------------------------------------------------------- #
# Cards (FR-006 – FR-010)
# --------------------------------------------------------------------------- #


class CardStatus(str, Enum):
    active = "active"
    rejected = "rejected"
    offer_accepted = "offer_accepted"


class CardBase(BaseModel):
    company: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Назва компанії (обов'язкове поле, FR-007)",
        examples=["Acme Corp"],
    )
    position: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Назва позиції (обов'язкове поле, FR-007)",
        examples=["Backend Engineer"],
    )
    vacancy_url: Optional[HttpUrl] = Field(
        default=None,
        description="Посилання на оригінальну вакансію",
        examples=["https://acme.example.com/jobs/42"],
    )
    requirements_text: Optional[str] = Field(
        default=None,
        max_length=5000,
        description="Текст вимог вакансії (FR-007, FR-003 розширення)",
        examples=["3+ роки Python, знання FastAPI"],
    )
    deadline: Optional[datetime] = Field(
        default=None,
        description="Дедлайн тестового завдання або співбесіди (FR-010)",
        examples=["2026-10-20T18:00:00Z"],
    )
    notifications_enabled: bool = Field(
        default=True, description="Чи увімкнені нагадування для цієї картки (FR-018)"
    )

    @field_validator("company", "position")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("поле не може бути порожнім рядком")
        return value


class CardCreate(CardBase):
    """Тіло запиту на створення картки (FR-007)."""

    stage_id: UUID = Field(
        ...,
        description="Етап, у якому створюється картка",
        examples=["22222222-2222-2222-2222-222222222222"],
    )
    links: list[HttpUrl] = Field(
        default_factory=list,
        max_length=50,
        description="Посилання, які створюються в одній транзакції з карткою",
    )
    notes: list["CardNoteCreate"] = Field(
        default_factory=list,
        max_length=50,
        description="Початкові нотатки; помилка відкочує створення всієї картки",
    )


class CardUpdate(BaseModel):
    """Часткове оновлення картки (PATCH, FR-008) — усі поля опційні."""

    company: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Нова назва компанії",
        examples=["Acme Corp"],
    )
    position: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Нова назва позиції",
        examples=["Senior Backend Engineer"],
    )
    vacancy_url: Optional[HttpUrl] = Field(
        default=None,
        description="Нове посилання на вакансію",
        examples=["https://acme.example.com/jobs/42"],
    )
    requirements_text: Optional[str] = Field(
        default=None,
        max_length=5000,
        description="Новий текст вимог вакансії",
    )
    deadline: Optional[datetime] = Field(
        default=None,
        description="Новий дедлайн (FR-010)",
        examples=["2026-10-20T18:00:00Z"],
    )
    notifications_enabled: Optional[bool] = Field(
        default=None,
        description="Увімкнути або вимкнути нагадування (FR-018)",
        examples=[False],
    )
    status: Optional[CardStatus] = Field(
        default=None,
        description="Закриття картки: 'rejected' або 'offer_accepted' (FR-006)",
        examples=["rejected"],
    )

    @model_validator(mode="after")
    def require_change(self) -> "CardUpdate":
        if not self.model_fields_set:
            raise ValueError("потрібно вказати хоча б одне поле для оновлення")
        for name in ("company", "position", "notifications_enabled", "status"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"поле {name} не може бути null")
        for name in ("company", "position"):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise ValueError(f"поле {name} не може бути порожнім рядком")
        return self


class CardMove(BaseModel):
    """Переміщення картки між етапами методом drag-and-drop (FR-004, FR-005)."""

    stage_id: UUID = Field(
        ...,
        description="Ідентифікатор цільового етапу",
        examples=["22222222-2222-2222-2222-222222222222"],
    )
    position_index: int = Field(
        ...,
        ge=0,
        description="Порядок картки в межах етапу (0 = перша зверху)",
        examples=[0],
    )


class CardOut(CardBase):
    id: UUID = Field(..., description="Ідентифікатор картки")
    board_id: UUID = Field(..., description="Дошка, якій належить картка")
    stage_id: UUID = Field(..., description="Поточний етап картки")
    status: CardStatus = Field(
        ..., description="Статус картки: активна або закрита (FR-006)"
    )
    # Not "position": that name is the job title inherited from CardBase (FR-007).
    position_index: int = Field(
        ..., ge=0, description="Порядок картки в межах етапу (0 = перша зверху)"
    )
    created_at: datetime = Field(..., description="Час створення")
    updated_at: datetime = Field(..., description="Час останньої зміни")

    model_config = {"from_attributes": True}


class CardListResponse(BaseModel):
    items: list[CardOut] = Field(..., description="Картки поточної сторінки")
    pagination: PaginationMeta = Field(
        ..., description="Параметри пагінації та загальна кількість"
    )


class AnalyticsPeriod(BaseModel):
    from_date: date = Field(
        ...,
        description=(
            "Початок включного періоду створення карток у форматі YYYY-MM-DD "
            "(UTC); формує когорту для звіту."
        ),
        examples=["2026-12-01"],
    )
    to_date: date = Field(
        ...,
        description=(
            "Кінець включного періоду створення карток у форматі YYYY-MM-DD "
            "(UTC); формує когорту для звіту."
        ),
        examples=["2026-12-08"],
    )

    @model_validator(mode="after")
    def validate_order(self) -> "AnalyticsPeriod":
        if self.from_date > self.to_date:
            raise ValueError("from_date не може бути пізніше за to_date")
        return self


class AnalyticsStageOut(BaseModel):
    stage_id: UUID = Field(..., description="Ідентифікатор етапу дошки")
    stage_name: str = Field(..., description="Назва етапу")
    order_index: int = Field(..., description="Порядок етапу у воронці")
    card_count: int = Field(
        ..., description="Унікальні картки когорти, що досягли цього чи пізнішого етапу"
    )
    conversion_rate: Optional[float] = Field(
        default=None,
        description=(
            "Конверсія з попереднього етапу у відсотках; null для першого етапу "
            "або якщо на попередньому етапі немає карток"
        ),
    )


class AnalyticsOut(BaseModel):
    from_date: date = Field(..., description="Початок включного періоду звіту")
    to_date: date = Field(..., description="Кінець включного періоду звіту")
    active_count: int = Field(
        ...,
        description="Кількість карток когорти з поточним статусом active",
    )
    closed_count: int = Field(
        ...,
        description=(
            "Кількість карток когорти з поточним статусом rejected "
            "або offer_accepted"
        ),
    )
    stages: list[AnalyticsStageOut] = Field(
        ...,
        description=(
            "Етапи у порядку дошки; кількість карток, що досягли цього чи "
            "пізнішого етапу, і конверсія відносно попереднього етапу."
        ),
    )


# --------------------------------------------------------------------------- #
# Card links (FR-009)
# --------------------------------------------------------------------------- #


class CardLinkCreate(BaseModel):
    url: HttpUrl = Field(
        ...,
        description="Посилання на тестове завдання (валідний URL)",
        examples=["https://github.com/acme/test-task"],
    )


class CardLinkOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор посилання")
    card_id: UUID = Field(..., description="Картка, до якої додано посилання")
    url: HttpUrl = Field(..., description="Посилання на тестове завдання")
    created_at: datetime = Field(..., description="Час додавання")

    model_config = {"from_attributes": True}


# --------------------------------------------------------------------------- #
# Stages (FR-003, FR-024)
# --------------------------------------------------------------------------- #


class DefaultStageInput(BaseModel):
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Назва стандартного етапу",
        examples=["Скринінг"],
    )
    order_index: int = Field(
        ...,
        ge=0,
        description="Позиція етапу в послідовності",
        examples=[0],
    )

    @field_validator("name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("назва етапу не може бути порожнім рядком")
        return value.strip()


class DefaultStageOut(BaseModel):
    id: UUID = Field(
        ...,
        description="Ідентифікатор стандартного етапу",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
    name: str = Field(..., description="Назва стандартного етапу", examples=["Відгук"])
    order_index: int = Field(
        ...,
        description="Позиція етапу в послідовності",
        examples=[0],
    )

    model_config = {"from_attributes": True}


class DefaultStageReplace(BaseModel):
    stages: list[DefaultStageInput] = Field(
        ...,
        description="Новий набір стандартних етапів у потрібному порядку",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "stages": [
                        {"name": "Відгук", "order_index": 0},
                        {"name": "Скринінг", "order_index": 1},
                    ]
                }
            ]
        }
    }

    @model_validator(mode="after")
    def names_must_be_unique(self) -> "DefaultStageReplace":
        names = [stage.name for stage in self.stages]
        if len(set(names)) != len(names):
            raise ValueError("назви стандартних етапів не можуть повторюватись")
        return self


# Backward-friendly aliases for API tests and clients.
DefaultStageCreate = DefaultStageInput
DefaultStagesReplace = DefaultStageReplace


class StageBase(BaseModel):
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Назва етапу (FR-003)",
        examples=["Технічне інтерв'ю"],
    )

    @field_validator("name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("назва етапу не може бути порожнім рядком")
        return value.strip()


class StageCreate(StageBase):
    order_index: Optional[int] = Field(
        default=None,
        ge=0,
        description="Порядок сортування етапу на дошці",
        examples=[4],
    )


class StageUpdate(BaseModel):
    name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Нова назва етапу",
        examples=["Фінальна бесіда"],
    )
    order_index: Optional[int] = Field(
        default=None,
        ge=0,
        description="Новий порядок сортування етапу",
        examples=[2],
    )

    @field_validator("name")
    @classmethod
    def not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("назва етапу не може бути порожнім рядком")
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_change(self) -> "StageUpdate":
        if not self.model_fields_set:
            raise ValueError("потрібно вказати хоча б одне поле для оновлення")
        return self


class StageOut(StageBase):
    id: UUID = Field(..., description="Ідентифікатор етапу")
    board_id: UUID = Field(..., description="Дошка, якій належить етап")
    order_index: int = Field(..., ge=0, description="Порядок сортування етапу на дошці")
    created_at: datetime = Field(..., description="Час створення етапу")

    model_config = {"from_attributes": True}


# --------------------------------------------------------------------------- #
# Card Notes (FR-011, FR-022)
# --------------------------------------------------------------------------- #


class NoteSource(str, Enum):
    candidate = "candidate"
    recruiter = "recruiter"
    ai = "ai"


class CardNoteCreate(BaseModel):
    content: str = Field(
        ...,
        min_length=1,
        max_length=3000,
        description="Текст нотатки або фідбеку (FR-011)",
        examples=["Скринінг пройдено. Запропонували технічне завдання до п'ятниці."],
    )
    source: NoteSource = Field(
        default=NoteSource.candidate,
        description="Джерело нотатки: кандидат, фідбек рекрутера або AI (FR-011, FR-022)",
        examples=["recruiter"],
    )

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("вміст нотатки не може бути порожнім рядком")
        return value.strip()


class CardNoteUpdate(BaseModel):
    content: str = Field(
        ...,
        min_length=1,
        max_length=3000,
        description="Оновлений текст нотатки",
        examples=["Уточнено дедлайн: понеділок 18:00."],
    )

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("вміст нотатки не може бути порожнім рядком")
        return value.strip()


class CardNoteOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор нотатки")
    card_id: UUID = Field(..., description="Картка, до якої належить нотатка")
    content: str = Field(..., description="Текст нотатки або фідбеку")
    source: NoteSource = Field(..., description="Джерело нотатки")
    created_at: datetime = Field(..., description="Час створення нотатки")
    updated_at: datetime = Field(..., description="Час останньої зміни нотатки")

    model_config = {"from_attributes": True}


# --------------------------------------------------------------------------- #
# Ментори та запрошення (FR-012, US-002)
# --------------------------------------------------------------------------- #


class MentorStatus(str, Enum):
    pending = "pending"
    accepted = "accepted"
    revoked = "revoked"


class InviteMentorRequest(BaseModel):
    email: EmailStr = Field(
        ...,
        examples=["mentor@example.com"],
        description="Email ментора, якого запрошують до перегляду дошки",
    )


class BoardMentorOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор запрошення/зв'язку")
    board_id: UUID = Field(..., description="Ідентифікатор дошки")
    mentor_id: UUID = Field(..., description="Ідентифікатор користувача-ментора")
    email: EmailStr = Field(..., description="Email ментора")
    status: MentorStatus = Field(
        ..., description="Поточний статус запрошення (pending, accepted, revoked)"
    )
    invite_token: Optional[str] = Field(
        default=None,
        examples=["k7X9vL2mQ8n4P1z0R3t5Y6u7I8o9W0e1"],  # pragma: allowlist secret
        description="Одноразовий токен запрошення",
    )
    invited_at: datetime = Field(..., description="Дата і час надсилання запрошення")
    accepted_at: Optional[datetime] = Field(
        default=None, description="Дата і час прийняття запрошення"
    )
    expires_at: Optional[datetime] = Field(
        default=None, description="Строк дії запрошення"
    )
    requires_password: bool = Field(
        default=False, description="Потрібна первинна активація акаунта"
    )

    model_config = {"from_attributes": True}


class AcceptInvitationRequest(BaseModel):
    password: Optional[str] = Field(
        default=None,
        min_length=8,
        max_length=128,
        examples=["correct-horse-battery"],
        description="Пароль для активації нового облікового запису ментора",
    )


class AcceptInvitationResponse(BaseModel):
    message: str = Field(..., examples=["Запрошення успішно прийнято"])
    board_id: UUID = Field(
        ...,
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
        description="Ідентифікатор дошки, до якої надано доступ",
    )
    status: MentorStatus = Field(
        default=MentorStatus.accepted,
        examples=["accepted"],
        description="Новий статус запрошення",
    )
    access_token: Optional[str] = Field(
        default=None,
        examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."],
        description="JWT токен, якщо під час прийняття було активовано акаунт із паролем",
    )
    token_type: str = Field(default="bearer", examples=["bearer"])
    user: Optional[UserOut] = None
    expires_in: Optional[int] = None


# --------------------------------------------------------------------------- #
# Коментарі ментора до карток (FR-013, US-002)
# --------------------------------------------------------------------------- #


class CommentCreate(BaseModel):
    content: str = Field(
        ...,
        min_length=1,
        max_length=3000,
        description="Текст коментаря (1–3000 символів)",
        examples=["Зверніть увагу на вимоги до Go, варто підготуватись."],
    )

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("вміст коментаря не може бути порожнім рядком")
        return value.strip()


class CommentOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор коментаря")
    card_id: UUID = Field(..., description="Картка, до якої належить коментар")
    author_id: UUID = Field(..., description="Ідентифікатор автора коментаря")
    author_name: str = Field(
        default="Користувач", description="Email автора як відображуване ім’я"
    )
    author_role: Optional[UserRole] = None
    content: str = Field(..., description="Текст коментаря")
    created_at: datetime = Field(..., description="Дата і час створення коментаря")

    model_config = {"from_attributes": True}


# Інструмент: Claude Code
# Застосування: Схеми звернень у підтримку (FR-025, US-001).
# Верифікація: tests/test_support.py (валідація порожніх полів і відповіді API).


class TicketStatus(str, Enum):
    open = "open"
    in_progress = "in_progress"
    closed = "closed"


def _not_blank(value: str, field_name: str) -> str:
    if not value.strip():
        raise ValueError(f"{field_name} не може бути порожнім")
    return value.strip()


class SupportTicketCreate(BaseModel):
    subject: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Тема звернення (1–200 символів)",
        examples=["Не приходить лист-запрошення ментору"],
    )
    message: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Текст звернення (1–5000 символів)",
        examples=["Запросив ментора 10 хвилин тому, лист так і не прийшов."],
    )

    @field_validator("subject")
    @classmethod
    def subject_not_blank(cls, value: str) -> str:
        return _not_blank(value, "тема звернення")

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        return _not_blank(value, "текст звернення")


class TicketMessageCreate(BaseModel):
    content: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Текст повідомлення (1–5000 символів)",
        examples=["Перевірили: лист потрапив у спам, додайте адресу в контакти."],
    )

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        return _not_blank(value, "текст повідомлення")


class SupportTicketStatusUpdate(BaseModel):
    status: TicketStatus = Field(..., description="Новий статус звернення")


class TicketMessageOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор повідомлення")
    ticket_id: UUID = Field(
        ..., description="Звернення, до якого належить повідомлення"
    )
    sender_id: UUID = Field(..., description="Автор повідомлення")
    sender_email: str = Field(..., description="Email автора повідомлення")
    sender_role: Optional[UserRole] = Field(
        default=None, description="Роль автора: користувач або адміністратор"
    )
    content: str = Field(..., description="Текст повідомлення")
    created_at: datetime = Field(..., description="Дата і час надсилання")


class SupportTicketOut(BaseModel):
    id: UUID = Field(..., description="Ідентифікатор звернення")
    author_id: UUID = Field(..., description="Автор звернення")
    author_email: str = Field(..., description="Email автора звернення")
    subject: str = Field(..., description="Тема звернення")
    status: TicketStatus = Field(..., description="Поточний статус звернення")
    created_at: datetime = Field(..., description="Дата і час створення")


class SupportTicketDetail(SupportTicketOut):
    messages: list[TicketMessageOut] = Field(
        default_factory=list,
        description="Листування в хронологічному порядку; перше — текст звернення",
    )
