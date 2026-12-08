/**
 * Інструмент: Claude Code
 * Застосування: Листування у зверненні в підтримку (FR-025, US-001): статус,
 * повідомлення в хронологічному порядку та форма відповіді, якої немає
 * в закритому зверненні.
 * Верифікація: tests/support.test.tsx, перевірка типів (tsc).
 */

import { useState, type FormEvent } from "react";
import type { SupportTicketDetail, TicketStatus } from "../api/types";

export const ticketStatusLabels: Record<TicketStatus, string> = {
  open: "Відкрите",
  in_progress: "В роботі",
  closed: "Закрите",
};

export function TicketStatusBadge({ status }: { status: TicketStatus }) {
  return <span className={`ticket-status ticket-status-${status}`}>{ticketStatusLabels[status]}</span>;
}

interface Props {
  ticket: SupportTicketDetail;
  onReply: (content: string) => Promise<void>;
}

export function TicketThread({ ticket, onReply }: Props) {
  const [reply, setReply] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!reply.trim()) {
      setError("Напишіть текст відповіді");
      return;
    }
    setSending(true);
    setError(null);
    try {
      await onReply(reply.trim());
      setReply("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не вдалося надіслати відповідь");
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="ticket-thread" aria-label="Листування">
      <header className="ticket-thread-header">
        <h2>{ticket.subject}</h2>
        <TicketStatusBadge status={ticket.status} />
      </header>
      <ul className="ticket-messages">
        {ticket.messages.map((message) => (
          <li
            key={message.id}
            className={`ticket-message${message.sender_role === "admin" ? " from-admin" : ""}`}
          >
            <div className="ticket-message-meta">
              {message.sender_role === "admin" ? "Підтримка" : message.sender_email} ·{" "}
              {new Date(message.created_at).toLocaleString("uk-UA", { dateStyle: "short", timeStyle: "short" })}
            </div>
            <p>{message.content}</p>
          </li>
        ))}
      </ul>
      {ticket.status === "closed" ? (
        <p className="ticket-closed-note">Звернення закрите.</p>
      ) : (
        <form className="ticket-reply" onSubmit={handleSubmit}>
          <label>
            Відповідь
            <textarea value={reply} onChange={(e) => setReply(e.target.value)} rows={3} maxLength={5000} />
          </label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" disabled={sending}>{sending ? "Надсилання..." : "Надіслати"}</button>
        </form>
      )}
    </section>
  );
}
