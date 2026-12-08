/**
 * Використання ШІ: GitHub Copilot — створено сторінку аналітики зі статусними
 * підсумками, воронкою, конверсією та пресетами/довільним періодом.
 * Верифікація: У браузері звірив дашборд із картками дошки та переконався,
 * що зміна пресета або дат оновлює результати.
 */

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../api/client";
import type { AnalyticsOut } from "../api/types";
import { useAuth } from "../context/AuthContext";

type Preset = "week" | "month" | "year" | "custom";

function toDateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function rangeForPreset(preset: Exclude<Preset, "custom">, now = new Date()) {
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const start = new Date(end);
  const days = preset === "week" ? 6 : preset === "month" ? 29 : 364;
  start.setDate(start.getDate() - days);
  return { fromDate: toDateInputValue(start), toDate: toDateInputValue(end) };
}

export function AnalyticsPage() {
  const { boardId, logout } = useAuth();
  const navigate = useNavigate();
  const [preset, setPreset] = useState<Preset>("month");
  const [range, setRange] = useState(() => rangeForPreset("month"));
  const [analytics, setAnalytics] = useState<AnalyticsOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!boardId) navigate("/board/setup", { replace: true });
  }, [boardId, navigate]);

  useEffect(() => {
    if (!boardId || !range.fromDate || !range.toDate || range.fromDate > range.toDate) {
      setLoading(false);
      setAnalytics(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    api.getAnalytics(boardId, range.fromDate, range.toDate)
      .then((data) => {
        if (!cancelled) setAnalytics(data);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setAnalytics(null);
          setError(formatApiError(err, "Не вдалося завантажити аналітику"));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [boardId, range.fromDate, range.toDate]);

  function choosePreset(value: Exclude<Preset, "custom">) {
    setPreset(value);
    setRange(rangeForPreset(value));
  }

  const maxCount = Math.max(1, ...(analytics?.stages.map((stage) => stage.card_count) ?? []));

  return (
    <div className="analytics-page">
      <header className="board-topbar">
        <h1>Аналітика заявок</h1>
        <div className="board-topbar-actions">
          <button className="secondary" type="button" onClick={() => navigate("/board")}>
            До дошки
          </button>
          <button className="secondary" type="button" onClick={logout}>Вийти</button>
        </div>
      </header>

      <main className="analytics-content">
        <section className="analytics-filters" aria-label="Фільтр періоду">
          <label>
            Період
            <select
              value={preset}
              onChange={(event) => {
                const value = event.target.value as Preset;
                if (value === "custom") setPreset(value);
                else choosePreset(value);
              }}
            >
              <option value="week">Останні 7 днів</option>
              <option value="month">Останні 30 днів</option>
              <option value="year">Останні 365 днів</option>
              <option value="custom">Довільний період</option>
            </select>
          </label>
          <label>
            Від
            <input
              type="date"
              value={range.fromDate}
              max={range.toDate}
              onChange={(event) => {
                setPreset("custom");
                setRange((current) => ({ ...current, fromDate: event.target.value }));
              }}
            />
          </label>
          <label>
            До
            <input
              type="date"
              value={range.toDate}
              min={range.fromDate}
              onChange={(event) => {
                setPreset("custom");
                setRange((current) => ({ ...current, toDate: event.target.value }));
              }}
            />
          </label>
        </section>

        {(!range.fromDate || !range.toDate || range.fromDate > range.toDate) && (
          <p className="form-error" role="alert">
            Вкажіть коректний діапазон: дата початку має бути не пізніше дати завершення.
          </p>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
        {loading && <p className="board-status">Завантаження аналітики...</p>}
        {!loading && !error && analytics && (
          <>
            <section className="analytics-summary" aria-label="Кількість заявок">
              <article className="analytics-summary-card">
                <span>Активні заявки</span>
                <strong>{analytics.active_count}</strong>
              </article>
              <article className="analytics-summary-card">
                <span>Закриті заявки</span>
                <strong>{analytics.closed_count}</strong>
              </article>
            </section>

            <section className="analytics-funnel" aria-labelledby="funnel-title">
              <h2 id="funnel-title">Воронка найму</h2>
              <p className="analytics-caption">
                Картки створені у вибраний період; поточний статус і накопичений прогрес воронки
                враховують зафіксовані переходи станом на зараз.
              </p>
              {analytics.stages.length === 0 ? (
                <p className="hint">На дошці ще немає етапів.</p>
              ) : (
                <ol className="funnel-list">
                  {analytics.stages.map((stage, index) => (
                    <li className="funnel-stage" key={stage.stage_id}>
                      {index > 0 && (
                        <p className="funnel-conversion">
                          Конверсія з «{analytics.stages[index - 1].stage_name}»:{" "}
                          {stage.conversion_rate === null
                            ? "—"
                            : `${stage.conversion_rate.toFixed(1)}%`}
                        </p>
                      )}
                      <div className="funnel-stage-heading">
                        <span>{stage.stage_name}</span>
                        <strong>{stage.card_count}</strong>
                      </div>
                      <div
                        className="funnel-bar-track"
                        role="img"
                        aria-label={`${stage.stage_name}: ${stage.card_count} карток`}
                      >
                        <div
                          className="funnel-bar"
                          style={{ width: `${(stage.card_count / maxCount) * 100}%` }}
                        />
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
