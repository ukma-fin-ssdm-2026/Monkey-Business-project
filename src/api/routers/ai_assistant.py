"""
Використання ШІ: Claude Code — ендпоінт AI-асистента (FR-022): генерує
ймовірні питання співбесіди за вимогами вакансії картки та зберігає їх
як нотатку з джерелом "ai".
Верифікація: tests/test_ai_assistant.py (права доступу, 503 без ключа,
збереження нотатки).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Path, status

from .. import llm
from ..auth import CandidateOrAdmin
from ..db import Repos
from ..domain import CardNote
from ..errors import ServiceUnavailableError, error_responses
from ..schemas import CardNoteOut

from .card_access import require_card

router = APIRouter(
    prefix="/boards/{board_id}/cards/{card_id}/ai-questions",
    tags=["AI Assistant"],
)


@router.post(
    "",
    response_model=CardNoteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Згенерувати питання співбесіди (AI-асистент)",
    description=(
        "Надсилає компанію, посаду та вимоги вакансії картки до Gemini API, "
        "отримує список імовірних питань співбесіди і зберігає його як "
        "нотатку картки з джерелом `ai` (FR-022). Доступно кандидату-власнику "
        "та адміну. Якщо AI-асистент не налаштований або недоступний — 503."
    ),
    responses={
        **error_responses("Картку або дошку не знайдено", "Некоректний ідентифікатор"),
        503: {"description": "AI-асистент не налаштований або недоступний"},
    },
)
def generate_ai_questions(
    user: CandidateOrAdmin,
    repos: Repos,
    board_id: UUID = Path(..., description="Ідентифікатор дошки"),
    card_id: UUID = Path(..., description="Ідентифікатор картки"),
) -> CardNoteOut:
    card = require_card(repos, board_id, card_id, user, write=True)
    try:
        text = llm.generate_interview_questions(
            card.company, card.position, card.requirements_text
        )
    except llm.LLMUnavailableError as exc:
        raise ServiceUnavailableError(str(exc)) from exc
    note = repos.notes.add(CardNote(card_id=card.id, content=text, source="ai"))
    return CardNoteOut.model_validate(note)
