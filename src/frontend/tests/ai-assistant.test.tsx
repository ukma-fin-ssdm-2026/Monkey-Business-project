/**
 * Інструмент: Claude Code
 * Застосування: Тести кнопки AI-асистента в модалці картки (FR-022).
 * Верифікація: Запуск vitest.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../src/api/client";
import { AuthProvider } from "../src/context/AuthContext";
import { CardModal } from "../src/components/CardModal";

const card = {
  id: "card", board_id: "board", stage_id: "stage", company: "Acme", position: "Engineer",
  vacancy_url: null, requirements_text: "Python, FastAPI", deadline: null,
  notifications_enabled: true, status: "active" as const, position_index: 0,
  created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z",
};

function renderModal(canWrite = true) {
  return render(
    <AuthProvider>
      <CardModal card={card} boardId="board" canWrite={canWrite} onClose={vi.fn()} onUpdated={vi.fn()} onDeleted={vi.fn()} />
    </AuthProvider>,
  );
}

const BUTTON = "Згенерувати питання співбесіди (AI)";

beforeEach(() => {
  vi.spyOn(api, "listLinks").mockResolvedValue([]);
  vi.spyOn(api, "listNotes").mockResolvedValue([]);
  vi.spyOn(api, "listMentors").mockResolvedValue([]);
  vi.spyOn(api, "listComments").mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("FR-022 AI assistant", () => {
  it("adds the generated questions as an AI note", async () => {
    const generate = vi.spyOn(api, "generateAiQuestions").mockResolvedValue({
      id: "ai-note", card_id: card.id, content: "1. Що таке ASGI?", source: "ai",
      created_at: card.created_at, updated_at: card.updated_at,
    });
    renderModal();

    fireEvent.click(await screen.findByRole("button", { name: BUTTON }));

    expect(await screen.findByText("1. Що таке ASGI?")).toBeTruthy();
    expect(generate).toHaveBeenCalledWith("board", "card");
    expect(screen.getAllByText("AI-асистент").length).toBeGreaterThan(0);
  });

  it("shows an error when the assistant is unavailable", async () => {
    vi.spyOn(api, "generateAiQuestions").mockRejectedValue(
      new ApiError(503, { error: { code: "SERVICE_UNAVAILABLE", message: "AI-асистент не налаштований на сервері" } } as never),
    );
    renderModal();

    fireEvent.click(await screen.findByRole("button", { name: BUTTON }));

    const alerts = await screen.findAllByRole("alert");
    expect(alerts.some((a) => a.textContent?.includes("AI-асистент не налаштований"))).toBe(true);
  });

  it("hides the button for read-only viewers", async () => {
    renderModal(false);
    await screen.findByText("Нотатки та фідбек");
    expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  });
});
