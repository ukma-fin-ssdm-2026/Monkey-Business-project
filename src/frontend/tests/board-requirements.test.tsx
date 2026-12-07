import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { DragDropContext, Droppable } from "@hello-pangea/dnd";
import { api } from "../src/api/client";
import type { CardOut } from "../src/api/types";
import { BoardPage, fetchAllCards, getMovePosition } from "../src/pages/BoardPage";
import { CardItem } from "../src/components/CardItem";

vi.mock("../src/context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "user-1", email: "candidate@example.com", role: "candidate" },
    boardId: "board-1", logout: vi.fn(), setBoardId: vi.fn(),
  }),
}));

vi.mock("../src/components/CardModal", () => ({
  CardModal: ({ card, onUpdated }: { card: CardOut; onUpdated: (c: CardOut) => void }) => (
    <button onClick={() => onUpdated({ ...card, status: "rejected" })}>Закрити вакансію</button>
  ),
}));

const card: CardOut = {
  id: "card-1", board_id: "board-1", stage_id: "stage-1",
  company: "Active Co", position: "Engineer", status: "active", position_index: 0,
  vacancy_url: null, requirements_text: null, deadline: "2020-01-01T00:00:00Z",
  notifications_enabled: true, created_at: "2020-01-01T00:00:00Z", updated_at: "2020-01-01T00:00:00Z",
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("FR-006 active board", () => {
  it.each([
    ["a", "stage-1", 1, ["closed-0", "closed-2", "b", "a"]],
    ["b", "stage-1", 0, ["closed-0", "b", "a", "closed-2"]],
    ["external", "stage-1", 1, ["closed-0", "a", "closed-2", "external", "b"]],
    ["external", "stage-1", 2, ["closed-0", "a", "closed-2", "b", "external"]],
    ["a", "empty-stage", 0, ["a"]],
  ])("preserves order with hidden cards when moving %s to %s at %s", (id, stageId, index, expected) => {
    const all: CardOut[] = [
      { ...card, id: "closed-0", position_index: 0, status: "rejected" },
      { ...card, id: "a", position_index: 1 },
      { ...card, id: "closed-2", position_index: 2, status: "offer_accepted" },
      { ...card, id: "b", position_index: 3 },
      { ...card, id: "external", stage_id: "stage-2", position_index: 0 },
    ];
    const moving = all.find((item) => item.id === id)!;
    const position = getMovePosition(all.filter((item) => item.status === "active"), moving, stageId, index);
    // Apply the server's insertion contract to the full list, then inspect
    // the actual order rather than asserting the helper's arithmetic alone.
    const destination = all.filter((item) => item.stage_id === stageId && item.id !== id);
    destination.splice(position, 0, moving);
    expect(destination.map((item) => item.id)).toEqual(expected);
  });

  it("uses the active filter on every page", async () => {
    vi.spyOn(api, "listCards")
      .mockResolvedValueOnce({ items: [card], pagination: { total: 2, limit: 100, offset: 0 } })
      .mockResolvedValueOnce({ items: [{ ...card, id: "card-2" }], pagination: { total: 2, limit: 100, offset: 100 } });
    expect(await fetchAllCards("board-1")).toHaveLength(2);
    expect(api.listCards).toHaveBeenNthCalledWith(1, "board-1", 100, 0, "active");
    expect(api.listCards).toHaveBeenNthCalledWith(2, "board-1", 100, 100, "active");
  });

  it("hides closed cards and removes a newly closed card without a reload", async () => {
    vi.spyOn(api, "listStages").mockResolvedValue([{ id: "stage-1", board_id: "board-1", name: "Відгук", order_index: 0, created_at: "2020-01-01T00:00:00Z" }]);
    vi.spyOn(api, "listCards").mockResolvedValue({
      items: [card, { ...card, id: "closed-1", company: "Rejected Co", status: "rejected" },
        { ...card, id: "closed-2", company: "Offer Co", status: "offer_accepted" }],
      pagination: { total: 3, limit: 100, offset: 0 },
    });
    render(<MemoryRouter><BoardPage /></MemoryRouter>);
    fireEvent.click(await screen.findByText("Active Co"));
    expect(screen.queryByText("Rejected Co")).toBeNull();
    expect(screen.queryByText("Offer Co")).toBeNull();
    fireEvent.click(screen.getByText("Закрити вакансію"));
    expect(screen.queryByText("Active Co")).toBeNull();
    expect(screen.queryByText("Закрити вакансію")).toBeNull();
    expect(api.listCards).toHaveBeenCalledTimes(1);
  });
});

describe("FR-017 overdue stages", () => {
  it.each([
    ["Скринінг", true], ["Технічне інтерв'ю", true], ["Технічне інтерв’ю", true],
    ["Відгук", false], ["Офер", false], ["Власний етап", false],
  ])("marks past deadlines in %s: %s", (stageName, overdue) => {
    const view = render(
      <DragDropContext onDragEnd={vi.fn()}><Droppable droppableId="stage-1">{(p) => (
        <div ref={p.innerRef} {...p.droppableProps}>
          <CardItem card={card} stageName={stageName} index={0} draggable={false} onOpen={vi.fn()} />{p.placeholder}
        </div>
      )}</Droppable></DragDropContext>,
    );
    expect(!!view.container.querySelector(".overdue")).toBe(overdue);
  });

  it.each([null, "2099-01-01T00:00:00Z", "invalid"])("does not mark deadline %s", (deadline) => {
    const view = render(<DragDropContext onDragEnd={vi.fn()}>
      <Droppable droppableId="stage-1">{(p) => <div ref={p.innerRef} {...p.droppableProps}>
        <CardItem card={{ ...card, deadline }} stageName="Скринінг" index={0} draggable={false} onOpen={vi.fn()} />{p.placeholder}
      </div>}</Droppable></DragDropContext>);
    expect(view.container.querySelector(".overdue")).toBeNull();
  });
});
