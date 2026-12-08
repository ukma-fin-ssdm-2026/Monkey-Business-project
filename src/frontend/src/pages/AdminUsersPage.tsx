/**
 * Інструмент: Copilot
 * Застосування: Сторінка FR-023 зі списком облікових записів та діями
 * блокування/розблокування для адміністратора.
 * Верифікація: Увійшов як адмін, переглянув список і пагінацію, заблокував
 * та розблокував тестовий акаунт і звірив зміну статусу в таблиці.
 * Використання ШІ: Claude Code — кнопка переходу до звернень (FR-025).
 */

import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../api/client";
import type { AdminUserListResponse, UserRole } from "../api/types";
import { useAuth } from "../context/AuthContext";

const PAGE_SIZE = 10;

const roleLabels: Record<UserRole, string> = {
  candidate: "Кандидат",
  mentor: "Ментор",
  admin: "Адміністратор",
};

export function AdminUsersPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [page, setPage] = useState<AdminUserListResponse | null>(null);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPage(await api.listAdminUsers(PAGE_SIZE, offset));
    } catch (err) {
      setError(formatApiError(err, "Не вдалося завантажити користувачів"));
    } finally {
      setLoading(false);
    }
  }, [offset]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  async function toggleUser(userId: string, isActive: boolean) {
    setSavingId(userId);
    setError(null);
    try {
      const updated = await api.updateAdminUserStatus(userId, { is_active: !isActive });
      setPage((current) => current && ({
        ...current,
        items: current.items.map((item) =>
          item.id === updated.id ? { ...item, is_active: updated.is_active } : item
        ),
      }));
    } catch (err) {
      setError(formatApiError(err, "Не вдалося змінити статус користувача"));
    } finally {
      setSavingId(null);
    }
  }

  const total = page?.pagination.total ?? 0;
  const canGoBack = offset > 0;
  const canGoForward = offset + PAGE_SIZE < total;

  return (
    <div className="admin-page">
      <header className="board-topbar">
        <h1>Користувачі</h1>
        <div className="board-topbar-actions">
          <button className="secondary" type="button" onClick={() => navigate("/admin/support")}>
            Звернення
          </button>
          <button className="secondary" type="button" onClick={() => navigate("/admin/default-stages")}>
            Стандартні етапи
          </button>
          <button className="secondary" type="button" onClick={logout}>Вийти</button>
        </div>
      </header>
      <main className="admin-content admin-users-content">
        {error && <p className="form-error" role="alert">{error}</p>}
        {loading ? <p>Завантаження користувачів...</p> : (
          <>
            <div className="admin-user-table-wrap">
              <table className="admin-user-table">
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Роль</th>
                    <th>Статус</th>
                    <th>Створено</th>
                    <th>Дія</th>
                  </tr>
                </thead>
                <tbody>
                  {page?.items.map((account) => (
                    <tr key={account.id}>
                      <td>{account.email}</td>
                      <td>{roleLabels[account.role]}</td>
                      <td className={`admin-user-status${account.is_active ? "" : " is-blocked"}`}>
                        {account.is_active ? "Активний" : "Заблокований"}
                      </td>
                      <td>{new Date(account.created_at).toLocaleDateString()}</td>
                      <td>
                        {account.id === user?.id ? "Поточний адміністратор" : (
                          <button
                            className={account.is_active ? "danger" : "secondary"}
                            type="button"
                            disabled={savingId === account.id}
                            onClick={() => void toggleUser(account.id, account.is_active)}
                          >
                            {savingId === account.id
                              ? "Збереження..."
                              : account.is_active ? "Заблокувати" : "Розблокувати"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {page?.items.length === 0 && (
                    <tr><td colSpan={5}>Користувачів не знайдено.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="admin-user-pagination">
              <span>
                {total === 0 ? "0 користувачів" : `${offset + 1}–${Math.min(offset + PAGE_SIZE, total)} з ${total}`}
              </span>
              <div className="board-topbar-actions">
                <button
                  className="secondary"
                  type="button"
                  disabled={!canGoBack}
                  onClick={() => setOffset((current) => Math.max(0, current - PAGE_SIZE))}
                >
                  Назад
                </button>
                <button
                  className="secondary"
                  type="button"
                  disabled={!canGoForward}
                  onClick={() => setOffset((current) => current + PAGE_SIZE)}
                >
                  Далі
                </button>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
