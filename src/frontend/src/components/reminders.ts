/**
 * Інструмент: Claude Code
 * Застосування: Вибір карток із дедлайном у найближчі 24 години для банера
 * нагадувань на дошці (FR-016, FR-018).
 * Верифікація: Юніт-тести tests/reminders.test.tsx; перевірено типи.
 */

import type { CardOut } from "../api/types";

export const REMINDER_WINDOW_MS = 24 * 60 * 60 * 1000;

/** Активні картки з увімкненими сповіщеннями, дедлайн яких настане менш ніж за 24 години (FR-016, FR-018). */
export function upcomingReminders(cards: CardOut[], now: number = Date.now()): CardOut[] {
  return cards
    .filter((card) => {
      if (card.status !== "active" || !card.notifications_enabled || !card.deadline) return false;
      const diff = new Date(card.deadline).getTime() - now;
      return diff > 0 && diff <= REMINDER_WINDOW_MS;
    })
    .sort((a, b) => new Date(a.deadline!).getTime() - new Date(b.deadline!).getTime());
}
