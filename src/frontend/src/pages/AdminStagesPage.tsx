/**
 * Інструмент: GitHub Copilot
 * Застосування: Адмінський інтерфейс перегляду, редагування, впорядкування
 * та повної заміни стандартних етапів (FR-024).
 * Верифікація: У браузері змінив, додав, видалив і переставив етапи, зберіг
 * набір; після реєстрації кандидата перевірив його етапи на новій дошці.
 * Використання ШІ: Copilot — додано перехід між адмінськими сторінками FR-023.
 * Верифікація: На сторінці етапів натиснув «Користувачі», а потім
 * «Стандартні етапи» й перевірив перехід в обидва боки.
 * Використання ШІ: Claude Code — кнопка переходу до звернень (FR-025).
 */

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DefaultStageOut } from "../api/types";

export function AdminStagesPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [stages, setStages] = useState<DefaultStageOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    api.listDefaultStages()
      .then(setStages)
      .catch((err) => setError(formatApiError(err, "Не вдалося завантажити етапи")))
      .finally(() => setLoading(false));
  }, []);

  function move(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= stages.length) return;
    const reordered = [...stages];
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    setStages(reordered.map((stage, order_index) => ({ ...stage, order_index })));
  }

  async function save() {
    if (stages.some((stage) => !stage.name.trim())) {
      setSuccess(null);
      setError("Неможливо зберегти етап: назва не може бути порожньою.");
      return;
    }

    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const saved = await api.replaceDefaultStages({
        stages: stages.map((stage, order_index) => ({
          name: stage.name.trim(),
          order_index,
        })),
      });
      setStages(saved);
      setSuccess("Етапи успішно збережено.");
    } catch (err) {
      setError(formatApiError(err, "Не вдалося зберегти етапи"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="admin-page">
      <header className="board-topbar">
        <h1>Стандартні етапи</h1>
        <div className="board-topbar-actions">
          <button className="secondary" type="button" onClick={() => navigate("/admin/support")}>
            Звернення
          </button>
          <button className="secondary" type="button" onClick={() => navigate("/admin/users")}>
            Користувачі
          </button>
          <button className="secondary" type="button" onClick={logout}>Вийти</button>
        </div>
      </header>
      <main className="admin-content">
        {loading ? <p>Завантаження...</p> : (
          <>
            {error && <p className="form-error" role="alert">{error}</p>}
            {success && <p className="form-success" role="status">{success}</p>}
            <div className="admin-stage-list">
              {stages.map((stage, index) => (
                <div className="admin-stage-row" key={stage.id}>
                  <input
                    value={stage.name}
                    maxLength={100}
                    aria-label={`Назва етапу ${index + 1}`}
                    onChange={(event) => {
                      setError(null);
                      setSuccess(null);
                      setStages((current) =>
                        current.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, name: event.target.value } : item
                        )
                      );
                    }}
                  />
                  <button className="secondary" type="button" disabled={index === 0} onClick={() => move(index, -1)}>Вгору</button>
                  <button className="secondary" type="button" disabled={index === stages.length - 1} onClick={() => move(index, 1)}>Вниз</button>
                  <button
                    className="danger"
                    type="button"
                    onClick={() => setStages((current) => current
                      .filter((_, itemIndex) => itemIndex !== index)
                      .map((item, order_index) => ({ ...item, order_index })))}
                  >
                    Видалити
                  </button>
                </div>
              ))}
            </div>
            <div className="admin-actions">
              <button
                className="secondary"
                type="button"
                onClick={() => setStages((current) => [
                  ...current,
                  { id: `new-${current.length}`, name: "", order_index: current.length },
                ])}
              >
                + Додати етап
              </button>
              <button type="button" disabled={saving} onClick={save}>
                {saving ? "Збереження..." : "Зберегти"}
              </button>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
