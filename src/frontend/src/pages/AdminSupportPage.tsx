/**
 * Інструмент: Claude Code
 * Застосування: Сторінка адміністратора «Звернення» (FR-025, US-001, PERF-3):
 * список усіх звернень з фільтром за статусом, автором і часом створення,
 * листування, відповідь і зміна статусу. Список опитується кожні 3 секунди,
 * тож нове звернення з'являється без перезавантаження сторінки (≤ 5 с).
 * Верифікація: tests/support.test.tsx (опитування з фіктивним таймером,
 * відповідь і закриття), перевірка типів (tsc).
 */

import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../api/client";
import type { SupportTicketDetail, SupportTicketOut, TicketStatus } from "../api/types";
import { TicketStatusBadge, TicketThread, ticketStatusLabels } from "../components/TicketThread";
import { useAuth } from "../context/AuthContext";

export const SUPPORT_POLL_MS = 3000;

export function AdminSupportPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<TicketStatus | "">("open");
  const [tickets, setTickets] = useState<SupportTicketOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<SupportTicketDetail | null>(null);
  const [savingStatus, setSavingStatus] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTickets = useCallback(async () => {
    try {
      setTickets(await api.listSupportTickets(filter || undefined));
      setError(null);
    } catch (err) {
      setError(formatApiError(err, "Не вдалося завантажити звернення"));
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    setLoading(true);
    void loadTickets();
    const timer = window.setInterval(() => void loadTickets(), SUPPORT_POLL_MS);
    return () => window.clearInterval(timer);
  }, [loadTickets]);

  async function openTicket(ticketId: string) {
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

  async function changeStatus(status: TicketStatus) {
    if (!selected) return;
    setSavingStatus(true);
    try {
      setSelected(await api.updateSupportTicketStatus(selected.id, { status }));
      await loadTickets();
    } catch (err) {
      setError(formatApiError(err, "Не вдалося змінити статус"));
    } finally {
      setSavingStatus(false);
    }
  }

  return (
    <div className="admin-page">
      <header className="board-topbar">
        <h1>Звернення</h1>
        <div className="board-topbar-actions">
          <button className="secondary" type="button" onClick={() => navigate("/admin/users")}>Користувачі</button>
          <button className="secondary" type="button" onClick={() => navigate("/admin/default-stages")}>
            Стандартні етапи
          </button>
          <button className="secondary" type="button" onClick={logout}>Вийти</button>
        </div>
      </header>
      <main className="admin-content support-content">
        <label className="support-filter">
          Статус
          <select value={filter} onChange={(e) => setFilter(e.target.value as TicketStatus | "")}>
            <option value="">Усі</option>
            {(Object.keys(ticketStatusLabels) as TicketStatus[]).map((status) => (
              <option key={status} value={status}>{ticketStatusLabels[status]}</option>
            ))}
          </select>
        </label>
        {error && <p className="form-error" role="alert">{error}</p>}
        {loading ? <p>Завантаження звернень...</p> : tickets.length === 0 ? (
          <p>Звернень немає.</p>
        ) : (
          <div className="admin-user-table-wrap">
            <table className="admin-user-table">
              <thead>
                <tr><th>Тема</th><th>Автор</th><th>Статус</th><th>Створено</th></tr>
              </thead>
              <tbody>
                {tickets.map((ticket) => (
                  <tr
                    key={ticket.id}
                    className={`ticket-row${selected?.id === ticket.id ? " is-selected" : ""}`}
                    onClick={() => void openTicket(ticket.id)}
                  >
                    <td><button type="button" className="link-button">{ticket.subject}</button></td>
                    <td>{ticket.author_email}</td>
                    <td><TicketStatusBadge status={ticket.status} /></td>
                    <td>{new Date(ticket.created_at).toLocaleString("uk-UA", { dateStyle: "short", timeStyle: "short" })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {selected && (
          <>
            <TicketThread ticket={selected} onReply={reply} />
            <div className="board-topbar-actions">
              {selected.status === "closed" ? (
                <button type="button" className="secondary" disabled={savingStatus} onClick={() => void changeStatus("in_progress")}>
                  Повернути в роботу
                </button>
              ) : (
                <button type="button" className="danger" disabled={savingStatus} onClick={() => void changeStatus("closed")}>
                  Закрити
                </button>
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
