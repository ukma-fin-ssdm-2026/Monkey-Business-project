/**
 * Інструмент: Claude Code
 * Застосування: Сторінка «Підтримка» для кандидата й ментора (FR-025, US-001):
 * форма звернення з темою й текстом (порожні поля не надсилаються) і розділ
 * «Мої звернення» з поточним статусом і відповідями адміністратора.
 * Верифікація: tests/support.test.tsx, перевірка типів (tsc).
 */

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../api/client";
import type { SupportTicketDetail, SupportTicketOut } from "../api/types";
import { TicketStatusBadge, TicketThread } from "../components/TicketThread";
import { useAuth } from "../context/AuthContext";

export function SupportPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [tickets, setTickets] = useState<SupportTicketOut[]>([]);
  const [selected, setSelected] = useState<SupportTicketDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadTickets = useCallback(async () => {
    try {
      setTickets(await api.listSupportTickets());
    } catch (err) {
      setError(formatApiError(err, "Не вдалося завантажити звернення"));
    }
  }, []);

  useEffect(() => {
    void loadTickets();
  }, [loadTickets]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!subject.trim() || !message.trim()) {
      setFormError("Заповніть тему і текст звернення");
      return;
    }
    setSending(true);
    setFormError(null);
    try {
      const created = await api.createSupportTicket({ subject: subject.trim(), message: message.trim() });
      setSubject("");
      setMessage("");
      setSelected(created);
      await loadTickets();
    } catch (err) {
      setFormError(formatApiError(err, "Не вдалося надіслати звернення"));
    } finally {
      setSending(false);
    }
  }

  async function openTicket(ticketId: string) {
    setError(null);
    try {
      setSelected(await api.getSupportTicket(ticketId));
    } catch (err) {
      setError(formatApiError(err, "Не вдалося відкрити звернення"));
    }
  }

  async function reply(content: string) {
    if (!selected) return;
    try {
      setSelected(await api.addSupportMessage(selected.id, { content }));
    } catch (err) {
      throw new Error(formatApiError(err, "Не вдалося надіслати відповідь"));
    }
    await loadTickets();
  }

  return (
    <div className="admin-page">
      <header className="board-topbar">
        <h1>Підтримка</h1>
        <div className="board-topbar-actions">
          <button className="secondary" type="button" onClick={() => navigate("/board")}>До дошки</button>
          <button className="secondary" type="button" onClick={logout}>Вийти</button>
        </div>
      </header>
      <main className="admin-content support-content">
        <form className="support-form" onSubmit={handleCreate} noValidate>
          <h2>Нове звернення</h2>
          <label>
            Тема
            <input value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={200} />
          </label>
          <label>
            Текст
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={4} maxLength={5000} />
          </label>
          {formError && <p className="form-error" role="alert">{formError}</p>}
          <button type="submit" disabled={sending}>{sending ? "Надсилання..." : "Надіслати"}</button>
        </form>

        <section aria-label="Мої звернення">
          <h2>Мої звернення</h2>
          {error && <p className="form-error" role="alert">{error}</p>}
          {tickets.length === 0 ? (
            <p>Звернень ще немає.</p>
          ) : (
            <ul className="ticket-list">
              {tickets.map((ticket) => (
                <li key={ticket.id}>
                  <button
                    type="button"
                    className={`ticket-list-item${selected?.id === ticket.id ? " is-selected" : ""}`}
                    onClick={() => void openTicket(ticket.id)}
                  >
                    <span className="ticket-subject">{ticket.subject}</span>
                    <TicketStatusBadge status={ticket.status} />
                    <span className="ticket-date">{new Date(ticket.created_at).toLocaleDateString("uk-UA")}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {selected && <TicketThread ticket={selected} onReply={reply} />}
      </main>
    </div>
  );
}
