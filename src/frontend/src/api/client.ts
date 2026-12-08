/**
 * Інструмент: Claude
 * Застосування: Єдина точка звернення фронтенду до API — обгортка над
 * fetch з усіма ендпоінтами з routers/*.py, auth.py, і розбором
 * ErrorResponse (schemas.py/errors.py) в типізований ApiError.
 * Верифікація: Кожен виклик звірено зі сигнатурою відповідного роутера
 * (метод, шлях, тіло, статус 204 для DELETE); e2e не ганяно (бекенд не
 * піднімався в цій сесії), перевірено типами (tsc) і продакшн-білдом.
 * Використання ШІ: Copilot — додано типізовані виклики списку користувачів
 * і блокування/розблокування FR-023.
 * Верифікація: Увійшов як адміністратор, відкрив список і в Network
 * перевірив GET-запит, PATCH після блокування та оновлення статусу в UI.
 * Використання ШІ: GitHub Copilot — додано типізований запит аналітики з
 * параметрами board_id, from_date та to_date (FR-019–FR-021).
 * Верифікація: У вкладці Network звірив шлях запиту, обидві дати й отриманий
 * JSON із відповіддю endpoint аналітики.
 * Використання ШІ: Claude Code — типізовані виклики звернень у підтримку (FR-025).
 * Верифікація: tests/support.test.tsx, перевірка типів (tsc).
 */

import type {
  AcceptInvitationRequest,
  AcceptInvitationResponse,
  AnalyticsOut,
  AdminUserListResponse,
  BoardMentorOut,
  BoardOut,
  CardCreate,
  CardLinkCreate,
  CardLinkOut,
  CardListResponse,
  CardMove,
  CardNoteCreate,
  CardNoteOut,
  CardNoteUpdate,
  CardOut,
  CardUpdate,
  CommentCreate,
  CommentOut,
  ErrorResponse,
  InviteMentorRequest,
  LoginRequest,
  RegisterRequest,
  StageCreate,
  StageOut,
  StageUpdate,
  SupportTicketCreate,
  SupportTicketDetail,
  SupportTicketOut,
  SupportTicketStatusUpdate,
  TicketMessageCreate,
  TicketStatus,
  DefaultStageOut,
  DefaultStageReplace,
  TokenResponse,
  UserOut,
  UserStatusUpdate,
} from "./types";

// У dev-режимі Vite проксіює /v1 та /health на бекенд (vite.config.ts),
// тож відносний шлях працює без CORS. У проді достатньо віддавати
// фронтенд через той самий origin/reverse-proxy, що й API, або
// задати VITE_API_BASE_URL на білд-час — бекенд при цьому не змінюється.
const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
export const API_REQUEST_TIMEOUT_MS = 10_000;

export class ApiError extends Error {
  code: string;
  status: number;
  requestId?: string;
  details: { field: string; message: string; provided_value: string | null }[];

  constructor(status: number, body: ErrorResponse) {
    super(body.error.message);
    this.name = "ApiError";
    this.code = body.error.code;
    this.status = status;
    this.requestId = body.error.request_id;
    this.details = body.error.details ?? [];
  }
}

/** Запит не дійшов до API або не дочекався відповіді; офлайн-черга (REL-2) повторює лише такі збої. */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

export function formatApiError(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.details && err.details.length > 0) {
      const detailsMsg = err.details.map((d) => d.message).join(", ");
      return `${err.message}: ${detailsMsg}`;
    }
    return err.message;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return fallback;
}

const TIMEOUT_MESSAGE = "API не відповів вчасно. Спробуйте ще раз пізніше.";

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

// Браузер сам обриває res.text() після abort(), але не кожна реалізація
// fetch (поліфіли, дублери в тестах) пов'язує тіло з signal. Гонка з
// signal гарантує, що дедлайн спрацює незалежно від реалізації.
function readBody(res: Response, signal: AbortSignal): Promise<string> {
  if (signal.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise<string>((resolve, reject) => {
    const onAbort = () => reject(new DOMException("Aborted", "AbortError"));
    signal.addEventListener("abort", onAbort, { once: true });
    res.text().then(
      (value) => {
        signal.removeEventListener("abort", onAbort);
        resolve(value);
      },
      (err: unknown) => {
        signal.removeEventListener("abort", onAbort);
        reject(err);
      },
    );
  });
}

let authToken: string | null = null;
export const SESSION_EXPIRED_EVENT = "tib:session-expired";

export function setAuthToken(token: string | null): void {
  authToken = token;
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {};
  const requestToken = path === "/v1/auth/login" || path === "/v1/auth/register" ? null : authToken;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (requestToken) headers["Authorization"] = `Bearer ${requestToken}`;

  let res: Response;
  let text: string;
  // Один дедлайн на весь обмін: і заголовки, і тіло (R5). Abort під час
  // res.text() теж відхиляє promise з AbortError, тож UI не зависає.
  const controller = new AbortController();
  const timeoutId = window.setTimeout(
    () => controller.abort(),
    API_REQUEST_TIMEOUT_MS,
  );
  try {
    try {
      res = await fetch(`${API_BASE}${path}`, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });
    } catch (err) {
      if (isAbortError(err)) throw new NetworkError(TIMEOUT_MESSAGE);
      throw new NetworkError(
        "Немає з'єднання з API. Перевірте, що бекенд запущено (docker compose up -d --build) і доступний.",
      );
    }

    if (res.status === 401 && requestToken && requestToken === authToken) {
      setAuthToken(null);
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    if (res.status === 204) {
      return undefined as T;
    }

    try {
      text = await readBody(res, controller.signal);
    } catch (err) {
      if (isAbortError(err)) throw new NetworkError(TIMEOUT_MESSAGE);
      throw new Error(`Запит не вдався: HTTP ${res.status}`);
    }
  } finally {
    window.clearTimeout(timeoutId);
  }

  let data: unknown;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error(`Запит не вдався: HTTP ${res.status}`);
    }
  }

  if (!res.ok) {
    if (
      typeof data === "object" &&
      data !== null &&
      "error" in data &&
      data.error
    ) {
      throw new ApiError(res.status, data as ErrorResponse);
    }
    throw new Error(`Запит не вдався: HTTP ${res.status}`);
  }

  return data as T;
}

export const api = {
  // --- auth ---
  register: (payload: RegisterRequest) =>
    request<TokenResponse>("POST", "/v1/auth/register", payload),
  login: (payload: LoginRequest) =>
    request<TokenResponse>("POST", "/v1/auth/login", payload),

  // --- boards ---
  listMyBoards: () => request<BoardOut[]>("GET", "/v1/boards"),
  getAnalytics: (boardId: string, fromDate: string, toDate: string) =>
    request<AnalyticsOut>(
      "GET",
      `/v1/boards/${boardId}/analytics?from_date=${encodeURIComponent(fromDate)}&to_date=${encodeURIComponent(toDate)}`,
    ),

  // --- stages ---
  listStages: (boardId: string) =>
    request<StageOut[]>("GET", `/v1/boards/${boardId}/stages`),
  createStage: (boardId: string, payload: StageCreate) =>
    request<StageOut>("POST", `/v1/boards/${boardId}/stages`, payload),
  updateStage: (boardId: string, stageId: string, payload: StageUpdate) =>
    request<StageOut>(
      "PATCH",
      `/v1/boards/${boardId}/stages/${stageId}`,
      payload,
    ),
  deleteStage: (boardId: string, stageId: string) =>
    request<void>("DELETE", `/v1/boards/${boardId}/stages/${stageId}`),

  // --- admin default stages ---
  listDefaultStages: () =>
    request<DefaultStageOut[]>("GET", "/v1/admin/default-stages"),
  replaceDefaultStages: (payload: DefaultStageReplace) =>
    request<DefaultStageOut[]>("PUT", "/v1/admin/default-stages", payload),
  listAdminUsers: (limit = 10, offset = 0) =>
    request<AdminUserListResponse>(
      "GET",
      `/v1/admin/users?limit=${limit}&offset=${offset}`,
    ),
  updateAdminUserStatus: (userId: string, payload: UserStatusUpdate) =>
    request<UserOut>("PATCH", `/v1/admin/users/${userId}`, payload),

  // --- support (FR-025) ---
  listSupportTickets: (status?: TicketStatus) =>
    request<SupportTicketOut[]>(
      "GET",
      `/v1/support/tickets${status ? `?status=${status}` : ""}`,
    ),
  createSupportTicket: (payload: SupportTicketCreate) =>
    request<SupportTicketDetail>("POST", "/v1/support/tickets", payload),
  getSupportTicket: (ticketId: string) =>
    request<SupportTicketDetail>("GET", `/v1/support/tickets/${ticketId}`),
  addSupportMessage: (ticketId: string, payload: TicketMessageCreate) =>
    request<SupportTicketDetail>(
      "POST",
      `/v1/support/tickets/${ticketId}/messages`,
      payload,
    ),
  updateSupportTicketStatus: (ticketId: string, payload: SupportTicketStatusUpdate) =>
    request<SupportTicketDetail>("PATCH", `/v1/support/tickets/${ticketId}`, payload),

  // --- cards ---
  listCards: (boardId: string, limit = 100, offset = 0, status?: CardOut["status"]) =>
    request<CardListResponse>(
      "GET",
      `/v1/boards/${boardId}/cards?limit=${limit}&offset=${offset}${status ? `&status=${status}` : ""}`,
    ),
  createCard: (boardId: string, payload: CardCreate) =>
    request<CardOut>("POST", `/v1/boards/${boardId}/cards`, payload),
  getCard: (boardId: string, cardId: string) =>
    request<CardOut>("GET", `/v1/boards/${boardId}/cards/${cardId}`),
  updateCard: (boardId: string, cardId: string, payload: CardUpdate) =>
    request<CardOut>(
      "PATCH",
      `/v1/boards/${boardId}/cards/${cardId}`,
      payload,
    ),
  deleteCard: (boardId: string, cardId: string) =>
    request<void>("DELETE", `/v1/boards/${boardId}/cards/${cardId}`),
  moveCard: (boardId: string, cardId: string, payload: CardMove) =>
    request<CardOut>(
      "POST",
      `/v1/boards/${boardId}/cards/${cardId}/move`,
      payload,
    ),

  // --- card links ---
  listLinks: (boardId: string, cardId: string) =>
    request<CardLinkOut[]>(
      "GET",
      `/v1/boards/${boardId}/cards/${cardId}/links`,
    ),
  createLink: (boardId: string, cardId: string, payload: CardLinkCreate) =>
    request<CardLinkOut>(
      "POST",
      `/v1/boards/${boardId}/cards/${cardId}/links`,
      payload,
    ),
  updateLink: (boardId: string, cardId: string, linkId: string, payload: CardLinkCreate) =>
    request<CardLinkOut>("PATCH", `/v1/boards/${boardId}/cards/${cardId}/links/${linkId}`, payload),
  deleteLink: (boardId: string, cardId: string, linkId: string) =>
    request<void>(
      "DELETE",
      `/v1/boards/${boardId}/cards/${cardId}/links/${linkId}`,
    ),

  // --- card notes ---
  listNotes: (boardId: string, cardId: string) =>
    request<CardNoteOut[]>(
      "GET",
      `/v1/boards/${boardId}/cards/${cardId}/notes`,
    ),
  createNote: (boardId: string, cardId: string, payload: CardNoteCreate) =>
    request<CardNoteOut>(
      "POST",
      `/v1/boards/${boardId}/cards/${cardId}/notes`,
      payload,
    ),
  // Claude Code: AI-асистент генерує питання співбесіди як нотатку (FR-022).
  generateAiQuestions: (boardId: string, cardId: string) =>
    request<CardNoteOut>(
      "POST",
      `/v1/boards/${boardId}/cards/${cardId}/ai-questions`,
    ),
  updateNote: (
    boardId: string,
    cardId: string,
    noteId: string,
    payload: CardNoteUpdate,
  ) =>
    request<CardNoteOut>(
      "PATCH",
      `/v1/boards/${boardId}/cards/${cardId}/notes/${noteId}`,
      payload,
    ),
  deleteNote: (boardId: string, cardId: string, noteId: string) =>
    request<void>(
      "DELETE",
      `/v1/boards/${boardId}/cards/${cardId}/notes/${noteId}`,
    ),

  // --- comments ---
  listComments: (boardId: string, cardId: string) =>
    request<CommentOut[]>(
      "GET",
      `/v1/boards/${boardId}/cards/${cardId}/comments`,
    ),
  createComment: (boardId: string, cardId: string, payload: CommentCreate) =>
    request<CommentOut>(
      "POST",
      `/v1/boards/${boardId}/cards/${cardId}/comments`,
      payload,
    ),
  deleteComment: (boardId: string, cardId: string, commentId: string) =>
    request<void>(
      "DELETE",
      `/v1/boards/${boardId}/cards/${cardId}/comments/${commentId}`,
    ),

  // --- mentors ---
  listMentors: (boardId: string) =>
    request<BoardMentorOut[]>("GET", `/v1/boards/${boardId}/mentors`),
  inviteMentor: (boardId: string, payload: InviteMentorRequest) =>
    request<BoardMentorOut>("POST", `/v1/boards/${boardId}/mentors`, payload),
  revokeMentor: (boardId: string, mentorId: string) =>
    request<void>("DELETE", `/v1/boards/${boardId}/mentors/${mentorId}`),

  // --- invitations ---
  getInvitation: (token: string) =>
    request<BoardMentorOut>("GET", `/v1/invitations/${token}`),
  acceptInvitation: (token: string, payload?: AcceptInvitationRequest) =>
    request<AcceptInvitationResponse>(
      "POST",
      `/v1/invitations/${token}/accept`,
      payload,
    ),
};
