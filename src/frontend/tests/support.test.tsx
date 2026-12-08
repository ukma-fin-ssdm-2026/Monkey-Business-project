/**
 * Інструмент: Claude Code
 * Застосування: Тести сторінок звернень у підтримку (FR-025, US-001, PERF-3):
 * валідація порожньої форми, створення звернення, поява нового звернення
 * в адміністратора без перезавантаження, відповідь і закриття.
 * Верифікація: запуск vitest.
 */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { api } from "../src/api/client";
import type { SupportTicketDetail, SupportTicketOut } from "../src/api/types";
import { SupportPage } from "../src/pages/SupportPage";
import { AdminSupportPage, SUPPORT_POLL_MS } from "../src/pages/AdminSupportPage";

vi.mock("../src/context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "user-1", email: "candidate@example.com", role: "candidate" },
    logout: vi.fn(),
  }),
}));

const ticket: SupportTicketOut = {
  id: "t-1", author_id: "user-1", author_email: "candidate@example.com",
  subject: "Не приходить лист", status: "open", created_at: "2026-12-08T10:00:00Z",
};
const detail: SupportTicketDetail = {
  ...ticket,
  messages: [{
    id: "m-1", ticket_id: "t-1", sender_id: "user-1", sender_email: "candidate@example.com",
    sender_role: "candidate", content: "Деталі", created_at: "2026-12-08T10:00:00Z",
  }],
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

describe("FR-025 support page", () => {
  it("does not send a ticket with an empty subject or text", async () => {
    vi.spyOn(api, "listSupportTickets").mockResolvedValue([]);
    const create = vi.spyOn(api, "createSupportTicket");
    render(<MemoryRouter><SupportPage /></MemoryRouter>);

    fireEvent.change(screen.getByLabelText("Тема"), { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "Надіслати" }));

    expect((await screen.findByRole("alert")).textContent).toContain("Заповніть тему і текст звернення");
    expect(create).not.toHaveBeenCalled();
  });

  it("creates a ticket and shows it under «Мої звернення»", async () => {
    vi.spyOn(api, "listSupportTickets").mockResolvedValueOnce([]).mockResolvedValue([ticket]);
    const create = vi.spyOn(api, "createSupportTicket").mockResolvedValue(detail);
    render(<MemoryRouter><SupportPage /></MemoryRouter>);

    fireEvent.change(screen.getByLabelText("Тема"), { target: { value: "Не приходить лист" } });
    fireEvent.change(screen.getByLabelText("Текст"), { target: { value: "Деталі" } });
    fireEvent.click(screen.getByRole("button", { name: "Надіслати" }));

    expect(await screen.findByRole("button", { name: /Не приходить лист/ })).toBeTruthy();
    expect(create).toHaveBeenCalledWith({ subject: "Не приходить лист", message: "Деталі" });
    expect(screen.getAllByText("Відкрите").length).toBeGreaterThan(0);
  });
});

describe("FR-025 admin support page", () => {
  it("shows a new ticket without reloading the page (PERF-3)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(api, "listSupportTickets").mockResolvedValueOnce([]).mockResolvedValue([ticket]);
    render(<MemoryRouter><AdminSupportPage /></MemoryRouter>);
    expect(await screen.findByText("Звернень немає.")).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(SUPPORT_POLL_MS); });

    expect(await screen.findByText("Не приходить лист")).toBeTruthy();
    expect(SUPPORT_POLL_MS).toBeLessThanOrEqual(5000);
  });

  it("replies to a ticket and closes it", async () => {
    vi.spyOn(api, "listSupportTickets").mockResolvedValue([ticket]);
    vi.spyOn(api, "getSupportTicket").mockResolvedValue(detail);
    const addMessage = vi.spyOn(api, "addSupportMessage").mockResolvedValue({
      ...detail, status: "in_progress",
      messages: [...detail.messages, { ...detail.messages[0], id: "m-2", sender_role: "admin", content: "Перевіряємо" }],
    });
    const updateStatus = vi.spyOn(api, "updateSupportTicketStatus").mockResolvedValue({ ...detail, status: "closed" });
    render(<MemoryRouter><AdminSupportPage /></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "Не приходить лист" }));
    fireEvent.change(await screen.findByLabelText("Відповідь"), { target: { value: "Перевіряємо" } });
    fireEvent.click(screen.getByRole("button", { name: "Надіслати" }));
    expect(await screen.findByText("Перевіряємо")).toBeTruthy();
    expect(addMessage).toHaveBeenCalledWith("t-1", { content: "Перевіряємо" });

    fireEvent.click(screen.getByRole("button", { name: "Закрити" }));
    expect(await screen.findByText("Звернення закрите.")).toBeTruthy();
    expect(updateStatus).toHaveBeenCalledWith("t-1", { status: "closed" });
  });
});
