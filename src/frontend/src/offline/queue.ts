/**
 * Інструмент: Claude Code
 * Застосування: Черга відкладених переміщень карток для REL-2. Зберігається в
 * IndexedDB, щоб пережити перезавантаження сторінки; надсилається у
 * хронологічному порядку після відновлення зв'язку.
 * Верифікація: tests/offline-queue.test.tsx.
 */

import { api, ApiError, NetworkError } from "../api/client";
import type { CardMove, CardOut } from "../api/types";

export interface QueuedMove {
  id: number;
  userId: string;
  boardId: string;
  cardId: string;
  payload: CardMove;
  createdAt: string;
}

export interface QueueStore {
  add(action: Omit<QueuedMove, "id">): Promise<void>;
  all(): Promise<QueuedMove[]>;
  remove(id: number): Promise<void>;
}

export function createMemoryStore(): QueueStore {
  let nextId = 1;
  let items: QueuedMove[] = [];
  return {
    async add(action) {
      items.push({ ...action, id: nextId++ });
    },
    async all() {
      return [...items];
    },
    async remove(id) {
      items = items.filter((item) => item.id !== id);
    },
  };
}

const DB_NAME = "tib-offline";
const STORE_NAME = "moves";

// IndexedDB reports failures as DOMException | null; promises should reject with an Error.
function storageError(cause: DOMException | null): Error {
  return new Error(cause ? `${cause.name}: ${cause.message}` : "Помилка IndexedDB");
}

function createIndexedDbStore(factory: IDBFactory): QueueStore {
  const open = () =>
    new Promise<IDBDatabase>((resolve, reject) => {
      const request = factory.open(DB_NAME, 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore(STORE_NAME, { keyPath: "id", autoIncrement: true });
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(storageError(request.error));
    });

  async function run<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
    const db = await open();
    try {
      return await new Promise<T>((resolve, reject) => {
        const transaction = db.transaction(STORE_NAME, mode);
        const request = work(transaction.objectStore(STORE_NAME));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onerror = () => reject(storageError(transaction.error));
        transaction.onabort = () => reject(storageError(transaction.error));
      });
    } finally {
      db.close();
    }
  }

  return {
    async add(action) {
      await run("readwrite", (store) => store.add(action));
    },
    // Автоінкрементний ключ зростає, тож getAll повертає дії в порядку додавання.
    all: () => run("readonly", (store) => store.getAll() as IDBRequest<QueuedMove[]>),
    async remove(id) {
      await run("readwrite", (store) => store.delete(id));
    },
  };
}

// Приватний режим браузера може забороняти IndexedDB: тоді черга живе лише
// до перезавантаження сторінки, але переміщення все одно не губляться одразу.
function createFallbackStore(primary: QueueStore): QueueStore {
  const memory = createMemoryStore();
  let broken = false;
  async function use<T>(work: (store: QueueStore) => Promise<T>): Promise<T> {
    if (!broken) {
      try {
        return await work(primary);
      } catch {
        broken = true;
      }
    }
    return work(memory);
  }
  return {
    add: (action) => use((store) => store.add(action)),
    all: () => use((store) => store.all()),
    remove: (id) => use((store) => store.remove(id)),
  };
}

let store: QueueStore =
  typeof indexedDB === "undefined" ? createMemoryStore() : createFallbackStore(createIndexedDbStore(indexedDB));

export function setQueueStore(next: QueueStore): void {
  store = next;
}

export async function enqueueMove(
  userId: string, boardId: string, cardId: string, payload: CardMove,
): Promise<void> {
  await store.add({ userId, boardId, cardId, payload, createdAt: new Date().toISOString() });
}

export async function pendingCount(userId: string, boardId: string): Promise<number> {
  return (await store.all()).filter((item) => item.userId === userId && item.boardId === boardId).length;
}

export interface FlushResult {
  sent: number;
  dropped: number;
  remaining: number;
}

type SendMove = (boardId: string, cardId: string, payload: CardMove) => Promise<unknown>;

let activeFlush: Promise<FlushResult> | null = null;

async function flush(userId: string, boardId: string, send: SendMove): Promise<FlushResult> {
  const mine = (await store.all()).filter((item) => item.userId === userId && item.boardId === boardId);
  let sent = 0;
  let dropped = 0;
  for (const action of mine) {
    try {
      await send(action.boardId, action.cardId, action.payload);
      sent += 1;
    } catch (err) {
      // The server refused this move for good (card or stage deleted, access
      // revoked): retrying cannot help and would block every later move.
      const rejected = err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 401;
      if (!rejected) {
        if (!(err instanceof NetworkError) && !(err instanceof ApiError)) {
          console.warn("Не вдалося надіслати відкладене переміщення", err);
        }
        break;
      }
      dropped += 1;
    }
    await store.remove(action.id);
  }
  return { sent, dropped, remaining: mine.length - sent - dropped };
}

/** Надсилає відкладені переміщення по одному, у порядку додавання; зупиняється на першому збої мережі. */
export function flushQueue(userId: string, boardId: string, send: SendMove = api.moveCard): Promise<FlushResult> {
  if (!activeFlush) {
    activeFlush = flush(userId, boardId, send).finally(() => {
      activeFlush = null;
    });
  }
  return activeFlush;
}

/** Повторює на клієнті те, що сервер робить при переміщенні: звільняє місце в старому етапі й вставляє картку в новий. */
export function applyMoveLocally(cards: CardOut[], cardId: string, payload: CardMove): CardOut[] {
  const moved = cards.find((card) => card.id === cardId);
  if (!moved) return cards;
  return cards.map((card) => {
    if (card.id === cardId) {
      return { ...card, stage_id: payload.stage_id, position_index: payload.position_index };
    }
    let position = card.position_index;
    if (card.stage_id === moved.stage_id && position > moved.position_index) position -= 1;
    if (card.stage_id === payload.stage_id && position >= payload.position_index) position += 1;
    return position === card.position_index ? card : { ...card, position_index: position };
  });
}
