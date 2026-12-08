/**
 * Інструмент: Claude
 * Застосування: TypeScript-типи фронтенду, побудовані 1:1 зі
 * src/api/schemas.py (жодного поля понад те, що реально повертає/приймає
 * бекенд).
 * Верифікація: Звірено вручну поле за полем з усіма Pydantic-схемами
 * schemas.py; коректність підтверджено компіляцією (`tsc -b`) та
 * продакшн-білдом (`vite build`) без помилок типів.
 * Використання ШІ: Copilot — додано типи пагінованого списку та зміни статусу
 * користувачів FR-023.
 * Верифікація: В адмінській таблиці звірив email, роль, дату та статус
 * користувачів із відповіддю API й перевірив, що дія відповідає статусу.
 * Використання ШІ: GitHub Copilot — додано TypeScript-типи періоду та
 * результату аналітики, включно з показниками воронки (FR-019–FR-021).
 * Верифікація: У браузері звірив назви й значення полів JSON-відповіді
 * аналітики з типами, що використовує сторінка.
 */

export type UserRole = "candidate" | "mentor" | "admin";

export interface BoardOut {
  id: string;
  owner_id: string;
  access: "owner" | "mentor";
  created_at: string;
}

export interface UserOut {
  id: string;
  email: string;
  role: UserRole;
  is_active: boolean;
}

export interface AdminUserOut extends UserOut {
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUserOut[];
  pagination: PaginationMeta;
}

export interface UserStatusUpdate {
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserOut;
}

export interface RegisterRequest {
  email: string;
  password: string;
  // Бекенд дозволяє реєстрацію лише з роллю candidate (auth.py:register),
  // інша роль -> 403 Forbidden, тож фронтенд її не пропонує.
  role: "candidate";
}

export interface LoginRequest {
  email: string;
  password: string;
}

export type CardStatus = "active" | "rejected" | "offer_accepted";

export interface CardOut {
  id: string;
  board_id: string;
  stage_id: string;
  company: string;
  position: string;
  vacancy_url: string | null;
  requirements_text: string | null;
  deadline: string | null;
  notifications_enabled: boolean;
  status: CardStatus;
  position_index: number;
  created_at: string;
  updated_at: string;
}

export interface CardCreate {
  links?: string[];
  notes?: CardNoteCreate[];
  company: string;
  position: string;
  vacancy_url?: string | null;
  requirements_text?: string | null;
  deadline?: string | null;
  notifications_enabled?: boolean;
  stage_id: string;
}

export interface CardUpdate {
  company?: string;
  position?: string;
  vacancy_url?: string | null;
  requirements_text?: string | null;
  deadline?: string | null;
  notifications_enabled?: boolean;
  status?: CardStatus;
}

export interface CardMove {
  stage_id: string;
  position_index: number;
}

export interface PaginationMeta {
  limit: number;
  offset: number;
  total: number;
}

export interface CardListResponse {
  items: CardOut[];
  pagination: PaginationMeta;
}

export interface AnalyticsStageOut {
  stage_id: string;
  stage_name: string;
  order_index: number;
  card_count: number;
  conversion_rate: number | null;
}

export interface AnalyticsOut {
  from_date: string;
  to_date: string;
  active_count: number;
  closed_count: number;
  stages: AnalyticsStageOut[];
}

export interface StageOut {
  id: string;
  board_id: string;
  name: string;
  order_index: number;
  created_at: string;
}

export interface StageCreate {
  name: string;
  order_index?: number | null;
}

export interface StageUpdate {
  name?: string;
  order_index?: number;
}

export interface DefaultStageOut {
  id: string;
  name: string;
  order_index: number;
}

export interface DefaultStageInput {
  name: string;
  order_index: number;
}

export interface DefaultStageReplace {
  stages: DefaultStageInput[];
}

export interface CardLinkOut {
  id: string;
  card_id: string;
  url: string;
  created_at: string;
}

export interface CardLinkCreate {
  url: string;
}

export type NoteSource = "candidate" | "recruiter" | "ai";

export interface CardNoteOut {
  id: string;
  card_id: string;
  content: string;
  source: NoteSource;
  created_at: string;
  updated_at: string;
}

export interface CardNoteCreate {
  content: string;
  source?: NoteSource;
}

export interface CardNoteUpdate {
  content: string;
}

export interface ErrorDetail {
  field: string;
  message: string;
  provided_value: string | null;
}

export interface ErrorBody {
  code: string;
  message: string;
  details: ErrorDetail[];
  request_id: string;
  documentation: string | null;
}

export interface ErrorResponse {
  error: ErrorBody;
}

// --- mentors / invitations ---

export type MentorStatus = "pending" | "accepted" | "revoked";

export interface BoardMentorOut {
  id: string;
  board_id: string;
  mentor_id: string | null;
  email: string;
  status: MentorStatus;
  invite_token: string | null;
  expires_at?: string | null;
  requires_password?: boolean;
  invited_at: string;
  accepted_at: string | null;
}

export interface InviteMentorRequest {
  email: string;
}

export interface AcceptInvitationRequest {
  password?: string;
}

export interface AcceptInvitationResponse {
  message: string;
  board_id: string;
  status: MentorStatus;
  access_token: string | null;
  user?: UserOut | null;
  expires_in?: number | null;
}

// --- comments ---

export interface CommentCreate {
  content: string;
}

export interface CommentOut {
  id: string;
  card_id: string;
  author_id: string;
  author_name?: string;
  author_role?: UserRole | null;
  content: string;
  created_at: string;
}

// --- support (FR-025) ---
export type TicketStatus = "open" | "in_progress" | "closed";

export interface SupportTicketCreate {
  subject: string;
  message: string;
}

export interface TicketMessageCreate {
  content: string;
}

export interface SupportTicketStatusUpdate {
  status: TicketStatus;
}

export interface TicketMessageOut {
  id: string;
  ticket_id: string;
  sender_id: string;
  sender_email: string;
  sender_role: UserRole | null;
  content: string;
  created_at: string;
}

export interface SupportTicketOut {
  id: string;
  author_id: string;
  author_email: string;
  subject: string;
  status: TicketStatus;
  created_at: string;
}

export interface SupportTicketDetail extends SupportTicketOut {
  messages: TicketMessageOut[];
}
