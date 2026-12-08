/**
 * Використання ШІ: GitHub Copilot — додано сценарії відображення зведених
 * показників, воронки й вибору довільних дат.
 * Верифікація: У браузері перевірив підсумки та запит аналітики після
 * введення власного дат.
 */

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { api } from "../src/api/client";
import type { AnalyticsOut } from "../src/api/types";
import { AnalyticsPage } from "../src/pages/AnalyticsPage";
import { AuthProvider } from "../src/context/AuthContext";

const report: AnalyticsOut = {
  from_date: "2026-11-01",
  to_date: "2026-11-30",
  active_count: 2,
  closed_count: 1,
  stages: [
    { stage_id: "stage-1", stage_name: "Відгук", order_index: 0, card_count: 3, conversion_rate: null },
    { stage_id: "stage-2", stage_name: "Скринінг", order_index: 1, card_count: 2, conversion_rate: 66.7 },
  ],
};

function storeCandidateSession() {
  const user = {
    id: "owner-id",
    email: "owner@example.com",
    role: "candidate",
    is_active: true,
  };
  const payload = btoa(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 }));
  localStorage.setItem("tib.token", `header.${payload}.signature`);
  localStorage.setItem("tib.user", JSON.stringify(user));
  localStorage.setItem("tib.board.owner-id", "board-id");
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <AnalyticsPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  storeCandidateSession();
  vi.spyOn(api, "getAnalytics").mockResolvedValue(report);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("AnalyticsPage", () => {
  it("shows status totals and a stage funnel with conversion", async () => {
    renderPage();

    expect(await screen.findByText("Воронка найму")).toBeTruthy();
    expect(screen.getByText("Активні заявки").parentElement?.textContent).toContain("2");
    expect(screen.getByText("Закриті заявки").parentElement?.textContent).toContain("1");
    expect(screen.getByText("Відгук")).toBeTruthy();
    expect(screen.getByText("Скринінг")).toBeTruthy();
    expect(screen.getByText(/66\.7%/)).toBeTruthy();
  });

  it("requests a custom inclusive date range", async () => {
    renderPage();
    await screen.findByText("Воронка найму");
    fireEvent.change(screen.getByLabelText("Від"), { target: { value: "2026-10-01" } });
    fireEvent.change(screen.getByLabelText("До"), { target: { value: "2026-10-31" } });

    await waitFor(() => {
      expect(api.getAnalytics).toHaveBeenLastCalledWith(
        "board-id",
        "2026-10-01",
        "2026-10-31",
      );
    });
  });
});
