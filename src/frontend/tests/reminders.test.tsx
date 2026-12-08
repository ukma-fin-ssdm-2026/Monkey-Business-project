/**
 * Інструмент: Claude Code
 * Застосування: Тести вибору карток для банера нагадувань (FR-016, FR-018).
 * Верифікація: Запуск vitest.
 */

import { describe, expect, it } from "vitest";
import type { CardOut } from "../src/api/types";
import { upcomingReminders } from "../src/components/reminders";

const NOW = Date.parse("2026-12-08T12:00:00Z");
const hours = (h: number) => new Date(NOW + h * 3600_000).toISOString();

const base: CardOut = {
  id: "c", board_id: "b", stage_id: "s", company: "Acme", position: "Dev",
  status: "active", position_index: 0, vacancy_url: null, requirements_text: null,
  deadline: hours(5), notifications_enabled: true,
  created_at: hours(-100), updated_at: hours(-100),
};

describe("FR-016 in-app reminders", () => {
  it("includes active cards due within 24 hours, soonest first", () => {
    const later = { ...base, id: "later", deadline: hours(20) };
    const sooner = { ...base, id: "sooner", deadline: hours(2) };
    expect(upcomingReminders([later, sooner], NOW).map((c) => c.id)).toEqual(["sooner", "later"]);
  });

  it.each([
    ["no deadline", { deadline: null }],
    ["more than 24h away", { deadline: hours(30) }],
    ["already past", { deadline: hours(-1) }],
    ["notifications off (FR-018)", { notifications_enabled: false }],
    ["closed card", { status: "rejected" as const }],
  ])("skips a card with %s", (_name, patch) => {
    expect(upcomingReminders([{ ...base, ...patch }], NOW)).toEqual([]);
  });
});
