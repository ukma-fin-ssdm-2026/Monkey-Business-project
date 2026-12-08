/**
 * ## Використання ШІ
 * - **Інструмент:** Claude Code.
 * - **Застосування:** тести офлайн-черги переміщень карток (REL-2): порядок
 *   надсилання, зупинка на збої мережі, відкидання відхилених сервером дій і
 *   поведінка дошки під час обриву та після відновлення зв'язку.
 * - **Верифікація:** запуск Vitest; очікувані значення виведено вручну.
 */

import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import type { DropResult } from "@hello-pangea/dnd";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, NetworkError } from "../src/api/client";
import type { CardOut, StageOut } from "../src/api/types";
import {
  applyMoveLocally,
  createMemoryStore,
  enqueueMove,
  flushQueue,
  pendingCount,
  setQueueStore,
} from "../src/offline/queue";
import { BoardPage } from "../src/pages/BoardPage";

let dragEnd: (result: DropResult) => Promise<void> | void = () => {};

vi.mock("@hello-pangea/dnd", () => ({
  DragDropContext: ({ onDragEnd, children }: { onDragEnd: typeof dragEnd; children: React.ReactNode }) => {
    dragEnd = onDragEnd;
    return <div>{children}</div>;
  },
}));

vi.mock("../src/components/StageColumn", () => ({
  StageColumn: ({ stage, cards }: { stage: StageOut; cards: CardOut[] }) => (
    <div data-testid={stage.id}>{cards.map((card) => card.id).join(",")}</div>
  ),
}));

// One stable function: BoardPage's loader depends on navigate's identity.
const navigate = vi.hoisted(() => vi.fn());
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));

vi.mock("../src/context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "user-1", email: "user@example.com", role: "candidate", is_active: true },
    boardId: "board-1",
    setBoardId: vi.fn(),
    logout: vi.fn(),
  }),
}));

function card(id: string, stageId: string, position: number): CardOut {
  return {
    id,
    board_id: "board-1",
    stage_id: stageId,
    company: id,
    position: "Engineer",
    vacancy_url: null,
    requirements_text: null,
    deadline: null,
    notifications_enabled: false,
    status: "active",
    position_index: position,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  };
}

const stages = [
  { id: "stage-1", board_id: "board-1", name: "Відгук", order_index: 0 },
  { id: "stage-2", board_id: "board-1", name: "Скринінг", order_index: 1 },
] as StageOut[];

function drop(cardId: string, from: string, to: string, index: number): DropResult {
  return {
    draggableId: cardId,
    source: { droppableId: from, index: 0 },
    destination: { droppableId: to, index },
  } as DropResult;
}

const offline = () => new NetworkError("Немає з'єднання з API.");
const apiError = (status: number) =>
  new ApiError(status, { error: { code: "ERR", message: "Відхилено", request_id: "r" } } as never);

beforeEach(() => {
  setQueueStore(createMemoryStore());
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("offline move queue", () => {
  it("sends queued moves in the order they were made", async () => {
    await enqueueMove("user-1", "board-1", "a", { stage_id: "s2", position_index: 0 });
    await enqueueMove("user-1", "board-1", "b", { stage_id: "s2", position_index: 1 });
    await enqueueMove("user-1", "board-1", "a", { stage_id: "s3", position_index: 0 });
    const send = vi.fn().mockResolvedValue(undefined);

    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 3, dropped: 0, remaining: 0 });
    expect(send.mock.calls.map((call) => [call[1], call[2].stage_id])).toEqual([["a", "s2"], ["b", "s2"], ["a", "s3"]]);
    expect(await pendingCount("user-1", "board-1")).toBe(0);
  });

  it("stops at the first network failure and keeps the rest for the next attempt", async () => {
    await enqueueMove("user-1", "board-1", "a", { stage_id: "s2", position_index: 0 });
    await enqueueMove("user-1", "board-1", "b", { stage_id: "s2", position_index: 1 });
    const send = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(offline());

    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 1, dropped: 0, remaining: 1 });
    expect(send).toHaveBeenCalledTimes(2);

    send.mockResolvedValue(undefined);
    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 1, dropped: 0, remaining: 0 });
    expect(send.mock.calls[2][1]).toBe("b");
  });

  it("drops a move the server rejects and continues with later ones", async () => {
    await enqueueMove("user-1", "board-1", "gone", { stage_id: "s2", position_index: 0 });
    await enqueueMove("user-1", "board-1", "b", { stage_id: "s2", position_index: 0 });
    const send = vi.fn().mockRejectedValueOnce(apiError(404)).mockResolvedValue(undefined);

    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 1, dropped: 1, remaining: 0 });
  });

  it.each([401, 500])("keeps the queue when the API answers %i", async (status) => {
    await enqueueMove("user-1", "board-1", "a", { stage_id: "s2", position_index: 0 });
    const send = vi.fn().mockRejectedValue(apiError(status));

    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 0, dropped: 0, remaining: 1 });
  });

  it("does not send moves queued by another user or for another board", async () => {
    await enqueueMove("user-2", "board-1", "a", { stage_id: "s2", position_index: 0 });
    await enqueueMove("user-1", "board-2", "b", { stage_id: "s2", position_index: 0 });
    const send = vi.fn().mockResolvedValue(undefined);

    await expect(flushQueue("user-1", "board-1", send)).resolves.toEqual({ sent: 0, dropped: 0, remaining: 0 });
    expect(send).not.toHaveBeenCalled();
    expect(await pendingCount("user-2", "board-1")).toBe(1);
  });

  it("mirrors the server's renumbering when a card moves to another stage", () => {
    const before = [card("a", "s1", 0), card("b", "s1", 1), card("c", "s1", 2), card("x", "s2", 0), card("y", "s2", 1)];
    const after = applyMoveLocally(before, "a", { stage_id: "s2", position_index: 1 });
    const layout = Object.fromEntries(after.map((item) => [item.id, `${item.stage_id}:${item.position_index}`]));

    expect(layout).toEqual({ a: "s2:1", b: "s1:0", c: "s1:1", x: "s2:0", y: "s2:2" });
  });

  it("mirrors the server's renumbering when a card moves down inside its stage", () => {
    const before = [card("a", "s1", 0), card("b", "s1", 1), card("c", "s1", 2)];
    const after = applyMoveLocally(before, "a", { stage_id: "s1", position_index: 2 });

    expect(Object.fromEntries(after.map((item) => [item.id, item.position_index]))).toEqual({ b: 0, c: 1, a: 2 });
  });
});

describe("board during a network outage (REL-2)", () => {
  async function renderBoard() {
    vi.spyOn(api, "listStages").mockResolvedValue(stages);
    vi.spyOn(api, "listCards").mockResolvedValue({
      items: [card("card-1", "stage-1", 0), card("card-2", "stage-1", 1)],
      pagination: { limit: 100, offset: 0, total: 2 },
    });
    render(<BoardPage />);
    await waitFor(() => expect(screen.getByTestId("stage-1").textContent).toBe("card-1,card-2"));
  }

  it("keeps moves on the board, shows the offline notice and syncs in order when the network returns", async () => {
    const move = vi.spyOn(api, "moveCard").mockRejectedValue(offline());
    await renderBoard();

    await act(async () => { await dragEnd(drop("card-1", "stage-1", "stage-2", 0)); });
    expect(screen.getByTestId("stage-2").textContent).toBe("card-1");
    expect(screen.getByRole("status").textContent).toContain("Офлайн-режим. Зміни збережено локально (1)");
    expect(document.querySelector(".banner-error")).toBeNull();

    await act(async () => { await dragEnd(drop("card-2", "stage-1", "stage-2", 1)); });
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("(2)"));
    expect(screen.getByTestId("stage-1").textContent).toBe("");
    expect(screen.getByTestId("stage-2").textContent).toBe("card-1,card-2");

    move.mockReset();
    move.mockResolvedValue(card("card-1", "stage-2", 0));
    vi.mocked(api.listCards).mockResolvedValue({
      items: [card("card-1", "stage-2", 0), card("card-2", "stage-2", 1)],
      pagination: { limit: 100, offset: 0, total: 2 },
    });
    await act(async () => { window.dispatchEvent(new Event("online")); });

    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect(move.mock.calls.map((call) => [call[1], call[2]])).toEqual([
      ["card-1", { stage_id: "stage-2", position_index: 0 }],
      ["card-2", { stage_id: "stage-2", position_index: 1 }],
    ]);
    expect(screen.getByTestId("stage-2").textContent).toBe("card-1,card-2");
  });

  it("still rolls back and reports a move the server refuses", async () => {
    vi.spyOn(api, "moveCard").mockRejectedValue(apiError(409));
    await renderBoard();

    await act(async () => { await dragEnd(drop("card-1", "stage-1", "stage-2", 0)); });

    expect(screen.getByTestId("stage-1").textContent).toBe("card-1,card-2");
    expect(document.querySelector(".banner-error")?.textContent).toContain("Відхилено");
    expect(screen.queryByRole("status")).toBeNull();
  });
});
