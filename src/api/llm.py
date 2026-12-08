"""
Використання ШІ: Claude Code — клієнт Gemini API для AI-асистента (FR-022):
генерація ймовірних питань співбесіди за вимогами вакансії.
Верифікація: tests/test_ai_assistant.py (виклик SDK підмінено фейком),
ручна перевірка на картці з вимогами вакансії.

Ключ береться з оточення GEMINI_API_KEY (Google AI Studio).
Без ключа функція кидає LLMUnavailableError, і API відповідає 503.
"""

from __future__ import annotations

import logging
import os

import httpx
from google import genai
from google.genai import errors, types

logger = logging.getLogger(__name__)

# Lite-модель з мінімальним «обдумуванням» відповідає за кілька секунд.
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
MAX_OUTPUT_TOKENS = 2000
# Нотатка картки обмежена 3000 символами (CardNoteCreate).
MAX_NOTE_LENGTH = 3000
TIMEOUT_MS = 60_000

SYSTEM_PROMPT = (
    "Ти допомагаєш кандидату підготуватися до технічної співбесіди. "
    "За описом вакансії склади 8–12 найімовірніших питань співбесіди: "
    "технічні питання за вимогами та кілька поведінкових. "
    "Пиши українською, нумерованим списком, одне питання на рядок, "
    "без вступу, відповідей і пояснень. Загальна довжина до 2500 символів."
)


class LLMUnavailableError(Exception):
    """AI-асистент не налаштований або Gemini API не відповів."""


def _build_prompt(company: str, position: str, requirements: str | None) -> str:
    parts = [f"Компанія: {company}", f"Посада: {position}"]
    if requirements and requirements.strip():
        parts.append(f"Вимоги вакансії:\n{requirements.strip()}")
    else:
        parts.append("Вимоги вакансії не вказані: орієнтуйся на назву посади.")
    return "\n\n".join(parts)


def _api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def _thinking_config(model: str) -> types.ThinkingConfig:
    # Gemini 3.x керується рівнем, 2.5 — бюджетом токенів; вимикаємо обидва.
    if model.startswith("gemini-2"):
        return types.ThinkingConfig(thinking_budget=0)
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)


def is_configured() -> bool:
    return bool(_api_key())


def generate_interview_questions(
    company: str, position: str, requirements: str | None
) -> str:
    """Повертає текст зі списком питань, не довший за MAX_NOTE_LENGTH."""
    api_key = _api_key()
    if not api_key:
        raise LLMUnavailableError("AI-асистент не налаштований на сервері")

    try:
        client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS)
        )
        response = client.models.generate_content(
            model=MODEL,
            contents=_build_prompt(company, position, requirements),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                thinking_config=_thinking_config(MODEL),
            ),
        )
        text = (response.text or "").strip()
    except (errors.APIError, httpx.HTTPError, ValueError) as exc:
        logger.warning("Gemini API call failed: %s", type(exc).__name__)
        raise LLMUnavailableError("Gemini API зараз недоступний") from exc

    if not text:
        # Порожня відповідь: модель заблокувала запит або нічого не згенерувала.
        raise LLMUnavailableError("AI-асистент не зміг згенерувати питання")
    if len(text) > MAX_NOTE_LENGTH:
        text = text[: MAX_NOTE_LENGTH - 1].rstrip() + "…"
    return text
