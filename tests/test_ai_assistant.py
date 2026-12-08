"""
Використання ШІ: Claude Code — тести AI-асистента (FR-022): роутер
ai_assistant і клієнт llm. Gemini API не викликається: SDK підмінено фейком.
Верифікація: pytest tests/test_ai_assistant.py.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from google.genai import errors

from src.api import llm
from src.api.domain import Board, Card, User
from src.api.errors import ForbiddenError, NotFoundError, ServiceUnavailableError
from src.api.routers import ai_assistant
from src.api.schemas import NoteSource

from tests.test_card_notes import _repositories


def _user(role: str = "candidate") -> User:
    return User(
        email=f"{uuid4().hex}@example.com",
        password_hash="unused",  # pragma: allowlist secret
        role=role,
    )


@pytest.fixture
def setup():
    repos = _repositories()
    owner = _user()
    board = repos.boards.add(Board(owner_id=owner.id))
    card = repos.cards.add(
        Card(
            board_id=board.id,
            stage_id=uuid4(),
            company="Acme",
            position="Python Developer",
            position_index=0,
            requirements_text="FastAPI, PostgreSQL, Docker",
        )
    )
    return repos, owner, board, card


# --------------------------------------------------------------------------- #
# Router
# --------------------------------------------------------------------------- #


def test_generate_saves_ai_note(monkeypatch, setup):
    repos, owner, board, card = setup
    calls = []

    def fake_generate(company, position, requirements):
        calls.append((company, position, requirements))
        return "1. Що таке ASGI?"

    monkeypatch.setattr(llm, "generate_interview_questions", fake_generate)

    result = ai_assistant.generate_ai_questions(owner, repos, board.id, card.id)

    assert calls == [("Acme", "Python Developer", "FastAPI, PostgreSQL, Docker")]
    assert result.source == NoteSource.ai
    assert result.content == "1. Що таке ASGI?"
    stored = repos.notes.list_for_card(card.id)
    assert len(stored) == 1 and stored[0].source == "ai"


def test_generate_maps_llm_error_to_503(monkeypatch, setup):
    repos, owner, board, card = setup

    def failing(*_args):
        raise llm.LLMUnavailableError("AI-асистент не налаштований на сервері")

    monkeypatch.setattr(llm, "generate_interview_questions", failing)

    with pytest.raises(ServiceUnavailableError):
        ai_assistant.generate_ai_questions(owner, repos, board.id, card.id)
    assert repos.notes.list_for_card(card.id) == []


def test_generate_rejects_foreign_board(monkeypatch, setup):
    repos, _owner, board, card = setup
    monkeypatch.setattr(llm, "generate_interview_questions", lambda *a: "x")

    with pytest.raises((ForbiddenError, NotFoundError)):
        ai_assistant.generate_ai_questions(_user(), repos, board.id, card.id)


def test_generate_rejects_unknown_card(monkeypatch, setup):
    repos, owner, board, _card = setup
    monkeypatch.setattr(llm, "generate_interview_questions", lambda *a: "x")

    with pytest.raises(NotFoundError):
        ai_assistant.generate_ai_questions(owner, repos, board.id, uuid4())


# --------------------------------------------------------------------------- #
# LLM client
# --------------------------------------------------------------------------- #


class _FakeModels:
    def __init__(self, text=None, error=None):
        self.text = text
        self.error = error
        self.kwargs = None

    def generate_content(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return SimpleNamespace(text=self.text)


def _install_fake_client(monkeypatch, models: _FakeModels) -> dict:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")  # pragma: allowlist secret
    created = {}

    def fake_client(**kwargs):
        created.update(kwargs)
        return SimpleNamespace(models=models)

    monkeypatch.setattr(llm.genai, "Client", fake_client)
    return created


def test_llm_without_key_is_unavailable(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    with pytest.raises(llm.LLMUnavailableError):
        llm.generate_interview_questions("Acme", "Dev", "Python")


def test_llm_returns_text_and_sends_card_data(monkeypatch):
    models = _FakeModels(text="  1. Питання  ")
    created = _install_fake_client(monkeypatch, models)

    text = llm.generate_interview_questions("Acme", "Dev", "Python, SQL")

    assert text == "1. Питання"
    assert created["api_key"] == "test-key"  # pragma: allowlist secret
    assert models.kwargs["model"] == llm.MODEL
    assert "Acme" in models.kwargs["contents"]
    assert "Python, SQL" in models.kwargs["contents"]
    assert models.kwargs["config"].system_instruction == llm.SYSTEM_PROMPT


def test_llm_prompt_without_requirements(monkeypatch):
    models = _FakeModels(text="1. Питання")
    _install_fake_client(monkeypatch, models)

    llm.generate_interview_questions("Acme", "Dev", None)

    assert "не вказані" in models.kwargs["contents"]


def test_llm_truncates_long_answer(monkeypatch):
    _install_fake_client(monkeypatch, _FakeModels(text="а" * 5000))

    text = llm.generate_interview_questions("Acme", "Dev", "Python")

    assert len(text) == llm.MAX_NOTE_LENGTH


@pytest.mark.parametrize("text", [None, "", "   "])
def test_llm_rejects_empty_or_blocked(monkeypatch, text):
    _install_fake_client(monkeypatch, _FakeModels(text=text))

    with pytest.raises(llm.LLMUnavailableError):
        llm.generate_interview_questions("Acme", "Dev", "Python")


@pytest.mark.parametrize(
    "error",
    [
        errors.ClientError(429, {"error": {"message": "quota", "status": "x"}}),
        errors.ServerError(503, {"error": {"message": "busy", "status": "x"}}),
        httpx.ConnectError("offline"),
    ],
)
def test_llm_wraps_sdk_errors(monkeypatch, error):
    _install_fake_client(monkeypatch, _FakeModels(error=error))

    with pytest.raises(llm.LLMUnavailableError):
        llm.generate_interview_questions("Acme", "Dev", "Python")


@pytest.mark.parametrize(
    ("model", "budget", "level"),
    [
        ("gemini-2.5-flash", 0, None),
        ("gemini-3.1-flash-lite", None, "MINIMAL"),
    ],
)
def test_thinking_is_minimised(model, budget, level):
    config = llm._thinking_config(model)

    assert config.thinking_budget == budget
    assert (config.thinking_level and config.thinking_level.name) == level
