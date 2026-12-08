/**
 * Інструмент: Claude
 * Застосування: Канбан-дошка — колонки-етапи (GET .../stages) та картки
 * (GET .../cards з догортанням сторінок), drag-and-drop між етапами
 * (POST .../cards/{id}/move), керування етапами й картками; доступ на
 * запис обмежено на UI так само, як require_board_access/CandidateOrAdmin
 * обмежують його на бекенді (auth.py).
 * Використання ШІ: GitHub Copilot — адмінська навігація до стандартних етапів;
 * кнопки дошки й менторів для адміна приховано.
 * Використання ШІ: Claude Code — кнопка «Підтримка» (FR-025).
 * Використання ШІ: Claude Code — банер «Дедлайн менш ніж за 24 години»
 * (FR-016); верифікація: tests/reminders.test.tsx, перевірка типів.
 * Верифікація: Вручну увійшов як адмін, перевірив відкриття налаштувань і
 * недоступність дошки та менторів; змінив, додав, видалив і переставив етапи,
 * зберіг набір, зареєстрував кандидата й перевірив етапи на новій дошці.
 * Використання ШІ: GitHub Copilot — додано навігацію кандидата до аналітики
 * зі сторінки дошки (US-006).
 * Верифікація: Увійшов кандидатом, відкрив дошку й перейшов кнопкою
 * «Аналітика» до дашборда.
 * Використання ШІ: Claude Code — офлайн-черга переміщень (REL-2): при збої
 * мережі переміщення лишається на дошці, зберігається локально й надсилається
 * після відновлення зв'язку; верифікація: tests/offline-queue.test.tsx.
 */

import { DragDropContext, type DropResult } from "@hello-pangea/dnd";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, NetworkError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { CardCreate, CardOut, StageOut } from "../api/types";
import { StageColumn } from "../components/StageColumn";
import { CardModal } from "../components/CardModal";
import { MentorsPanel } from "../components/MentorsPanel";
import { upcomingReminders } from "../components/reminders";
import { applyMoveLocally, enqueueMove, flushQueue, pendingCount } from "../offline/queue";

const MAX_CARD_PAGES = 1000;
const SYNC_RETRY_MS = 15_000;

export function getMovePosition(
  cards: CardOut[], card: CardOut, stageId: string, visibleIndex: number,
): number {
  const destination = cards
    .filter((item) => item.id !== card.id && item.stage_id === stageId && item.status === "active")
    .sort((a, b) => a.position_index - b.position_index);
  // The API inserts among ALL cards, including hidden closed cards. Preserve
  // their positions when translating the visible drag-and-drop index.
  const targetPosition = destination[visibleIndex]?.position_index ??
    (destination.length ? destination[destination.length - 1].position_index + 1 : 0);
  return card.stage_id === stageId && card.position_index < targetPosition
    ? targetPosition - 1 : targetPosition;
}

export async function fetchAllCards(boardId: string): Promise<CardOut[]> {
  const limit = 100;
  let offset = 0;
  const all: CardOut[] = [];
  const seenCardIds = new Set<string>();

  for (let pageIndex = 0; pageIndex < MAX_CARD_PAGES; pageIndex += 1) {
    const page = await api.listCards(boardId, limit, offset, "active");
    const newItems = page.items.filter((item) => !seenCardIds.has(item.id));
    if (page.items.length > 0 && newItems.length === 0) {
      throw new Error("API повернув сторінку карток без нового прогресу");
    }
    newItems.forEach((item) => seenCardIds.add(item.id));
    all.push(...newItems);
    if (all.length >= page.pagination.total) return all;
    if (page.items.length === 0) {
      throw new Error("API повернув неповний список карток");
    }
    offset += limit;
  }

  throw new Error("Не вдалося завантажити всі картки: перевищено ліміт сторінок");
}

export function BoardPage() {
  const { user, boardId, setBoardId, logout } = useAuth();
  const navigate = useNavigate();

  const [stages, setStages] = useState<StageOut[]>([]);
  const [cards, setCards] = useState<CardOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [showMentors, setShowMentors] = useState(false);
  const [pendingMoves, setPendingMoves] = useState(0);

  const canWrite = user?.role === "candidate" || user?.role === "admin";

  const load = useCallback(async () => {
    if (!boardId) return;
    setLoading(true);
    setError(null);
    try {
      const [stagesData, cardsData] = await Promise.all([
        api.listStages(boardId),
        fetchAllCards(boardId),
      ]);
      setStages([...stagesData].sort((a, b) => a.order_index - b.order_index));
      setCards(cardsData);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (err.status === 403) {
          setCards([]);
          setStages([]);
          setSelectedCardId(null);
          navigate("/board/setup", { replace: true });
        }
      } else {
        setError(err instanceof Error ? err.message : "Не вдалося завантажити дошку");
      }
    } finally {
      setLoading(false);
    }
  }, [boardId, navigate]);

  useEffect(() => {
    load();
  }, [load]);

  const userId = user?.id;
  const syncQueue = useCallback(async () => {
    if (!boardId || !userId) return;
    if ((await pendingCount(userId, boardId)) === 0) {
      setPendingMoves(0);
      return;
    }
    const result = await flushQueue(userId, boardId);
    setPendingMoves(result.remaining);
    if (result.dropped > 0) {
      setError(`Сервер відхилив відкладені переміщення (${result.dropped}): картку або етап змінено чи видалено.`);
    }
    // Reload only once the queue is empty: an earlier reload would replace
    // the moves still shown locally with the server's older state.
    if (result.remaining === 0 && result.sent + result.dropped > 0) await load();
  }, [boardId, userId, load]);

  useEffect(() => {
    syncQueue();
    window.addEventListener("online", syncQueue);
    return () => window.removeEventListener("online", syncQueue);
  }, [syncQueue]);

  // The "online" event is not reliable (captive portals, API down while the
  // network is up), so pending moves are also retried on a timer.
  useEffect(() => {
    if (pendingMoves === 0) return;
    const timer = window.setInterval(syncQueue, SYNC_RETRY_MS);
    return () => window.clearInterval(timer);
  }, [pendingMoves, syncQueue]);

  useEffect(() => {
    if (user?.role !== "mentor") return;
    let cancelled = false;
    const checkAccess = async () => {
      try {
        const boards = await api.listMyBoards();
        if (!cancelled && !boards.some((board) => board.id === boardId)) {
          setCards([]);
          setStages([]);
          setSelectedCardId(null);
          navigate("/board/setup", { replace: true });
        }
      } catch {
        // A 401 is handled centrally. A network outage is not a revocation.
      }
    };
    const timer = window.setInterval(checkAccess, 15_000);
    window.addEventListener("focus", checkAccess);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.removeEventListener("focus", checkAccess);
    };
  }, [boardId, user?.role, navigate]);

  useEffect(() => {
    if (!boardId) navigate("/board/setup", { replace: true });
  }, [boardId, navigate]);

  if (!boardId) {
    return null;
  }

  async function handleDragEnd(result: DropResult) {
    if (!boardId || !canWrite) return;
    const { destination, source, draggableId } = result;
    if (!destination) return;
    if (
      destination.droppableId === source.droppableId &&
      destination.index === source.index
    ) {
      return;
    }

    const card = cards.find((c) => c.id === draggableId);
    if (!card) return;
    const positionIndex = getMovePosition(cards, card, destination.droppableId, destination.index);
    const move = { stage_id: destination.droppableId, position_index: positionIndex };

    async function keepLocally() {
      if (!boardId || !userId) return;
      await enqueueMove(userId, boardId, draggableId, move);
      setCards(applyMoveLocally(cards, draggableId, move));
      setPendingMoves((count) => count + 1);
    }

    // Earlier moves are still waiting: sending this one first would apply
    // them on the server in the wrong order.
    if (pendingMoves > 0) {
      await keepLocally();
      syncQueue();
      return;
    }

    // Оптимістичне оновлення: переносимо картку локально одразу.
    const previousCards = cards;
    const withoutCard = cards.filter((c) => c.id !== draggableId);
    const destCards = withoutCard
      .filter((c) => c.stage_id === destination.droppableId)
      .sort((a, b) => a.position_index - b.position_index);
    destCards.splice(destination.index, 0, {
      ...card,
      stage_id: destination.droppableId,
      position_index: destination.index,
    });
    const rest = withoutCard.filter((c) => c.stage_id !== destination.droppableId);
    setCards([...rest, ...destCards]);

    try {
      await api.moveCard(boardId, draggableId, move);
      await load();
    } catch (err) {
      if (err instanceof NetworkError && userId) {
        await keepLocally();
        return;
      }
      setCards(previousCards);
      setError(err instanceof ApiError ? err.message : "Не вдалося перемістити картку");
    }
  }

  async function handleAddCard(stageId: string, payload: Omit<CardCreate, "stage_id">) {
    if (!boardId) return;
    const created = await api.createCard(boardId, { ...payload, stage_id: stageId });
    setCards((previous) => [...previous, created]);
  }

  async function handleAddStage() {
    if (!boardId) return;
    const name = window.prompt("Назва нового етапу");
    if (!name || !name.trim()) return;
    try {
      await api.createStage(boardId, { name: name.trim() });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не вдалося створити етап");
    }
  }

  async function handleRenameStage(stageId: string, name: string) {
    if (!boardId) return;
    try {
      await api.updateStage(boardId, stageId, { name });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не вдалося перейменувати етап");
    }
  }

  async function handleDeleteStage(stageId: string) {
    if (!boardId) return;
    if (!window.confirm("Видалити цей етап?")) return;
    try {
      await api.deleteStage(boardId, stageId);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не вдалося видалити етап");
    }
  }

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;
  const reminders = canWrite ? upcomingReminders(cards) : [];

  return (
    <div className="board-page">
      <header className="board-topbar">
        <div>
          <h1>Tech Interview Board</h1>
          <span className="board-id-hint">board_id: {boardId}</span>
        </div>
        <div className="board-topbar-actions">
          <span className="current-user">
            {user?.email} ({user?.role})
          </span>
          {user?.role === "admin" && (
            <button
              className="secondary"
              onClick={() => navigate("/admin/default-stages")}
            >
              Налаштування етапів
            </button>
          )}
          {user?.role === "candidate" && (
            <button
              className="secondary"
              onClick={() => navigate("/analytics")}
            >
              Аналітика
            </button>
          )}
          {user?.role !== "admin" && (
            <button className="secondary" onClick={() => navigate("/support")}>
              Підтримка
            </button>
          )}
          {user?.role !== "admin" && (
            <button
              className="secondary"
              onClick={() => setShowMentors(true)}
            >
              Ментори
            </button>
          )}
          {/* У кандидата лише власна дошка — перемикати нема на що. */}
          {user?.role !== "candidate" && (
            <button
              className="secondary"
              onClick={() => navigate("/board/setup")}
            >
              Змінити дошку
            </button>
          )}
          <button className="secondary" onClick={logout}>
            Вийти
          </button>
        </div>
      </header>

      {error && (
        <div className="banner-error">
          {error}
          <button className="icon-button" onClick={() => setError(null)}>
            ✕
          </button>
        </div>
      )}

      {pendingMoves > 0 && (
        <div className="banner-offline" role="status">
          Офлайн-режим. Зміни збережено локально ({pendingMoves}) — вони надішлються після відновлення зв'язку.
        </div>
      )}

      {reminders.length > 0 && (
        <div className="banner-reminder" role="status">
          <strong>Дедлайн менш ніж за 24 години:</strong>
          <ul>
            {reminders.map((card) => (
              <li key={card.id}>
                <button className="link-button" onClick={() => setSelectedCardId(card.id)}>
                  {card.company} — {card.position}
                </button>{" "}
                ({new Date(card.deadline!).toLocaleString("uk-UA", { dateStyle: "short", timeStyle: "short" })})
              </li>
            ))}
          </ul>
        </div>
      )}

      {loading ? (
        <p className="board-status">Завантаження дошки...</p>
      ) : (
        <DragDropContext onDragEnd={handleDragEnd}>
          <div className="board-columns">
            {stages.map((stage) => (
              <StageColumn
                key={stage.id}
                stage={stage}
                cards={cards
                  .filter((c) => c.stage_id === stage.id && c.status === "active")
                  .sort((a, b) => a.position_index - b.position_index)}
                canWrite={!!canWrite}
                onOpenCard={setSelectedCardId}
                onAddCard={handleAddCard}
                onRenameStage={handleRenameStage}
                onDeleteStage={handleDeleteStage}
              />
            ))}
            {canWrite && (
              <button className="add-stage-button" onClick={handleAddStage}>
                + Етап
              </button>
            )}
          </div>
        </DragDropContext>
      )}

      {selectedCard && boardId && (
        <CardModal
          boardId={boardId}
          card={selectedCard}
          canWrite={!!canWrite}
          onClose={() => setSelectedCardId(null)}
          onUpdated={(updated) => {
            setCards((prev) => updated.status === "active"
              ? prev.map((c) => (c.id === updated.id ? updated : c))
              : prev.filter((c) => c.id !== updated.id));
            if (updated.status !== "active") setSelectedCardId(null);
          }}
          onDeleted={(cardId) => {
            setCards((prev) => prev.filter((c) => c.id !== cardId));
            setSelectedCardId(null);
          }}
        />
      )}

      {showMentors && boardId && (
        <MentorsPanel
          boardId={boardId}
          canWrite={!!canWrite}
          onClose={() => setShowMentors(false)}
        />
      )}
    </div>
  );
}
