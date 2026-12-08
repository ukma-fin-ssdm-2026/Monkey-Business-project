/**
 * Інструмент: Copilot
 * Застосування: UI-регресія FR-023 — завантаження списку та блокування/
 * розблокування користувача з адмінської сторінки.
 * Верифікація: Увійшов як адмін, відкрив сторінку, натиснув «Заблокувати»,
 * а потім «Розблокувати» й перевірив статус у рядку користувача.
 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/api/client";
import { AdminUsersPage } from "../src/pages/AdminUsersPage";

const state = vi.hoisted(() => ({
  navigate: vi.fn(),
  logout: vi.fn(),
  user: { id: "admin-id", email: "admin@example.com", role: "admin", is_active: true },
}));

vi.mock("react-router-dom", () => ({
  useNavigate: () => state.navigate,
}));

vi.mock("../src/context/AuthContext", () => ({
  useAuth: () => ({ user: state.user, logout: state.logout }),
}));

vi.mock("../src/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/client")>();
  return {
    ...actual,
    api: {
      listAdminUsers: vi.fn(),
      updateAdminUserStatus: vi.fn(),
    },
  };
});

const admin = {
  id: "admin-id",
  email: "admin@example.com",
  role: "admin" as const,
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
};
const candidate = {
  id: "candidate-id",
  email: "candidate@example.com",
  role: "candidate" as const,
  is_active: true,
  created_at: "2026-02-01T00:00:00Z",
};

beforeEach(() => {
  vi.mocked(api.listAdminUsers).mockResolvedValue({
    items: [admin, candidate],
    pagination: { limit: 10, offset: 0, total: 2 },
  });
  vi.mocked(api.updateAdminUserStatus).mockResolvedValue({
    id: candidate.id,
    email: candidate.email,
    role: candidate.role,
    is_active: false,
  });
});

afterEach(() => cleanup());

describe("AdminUsersPage", () => {
  it("loads the user list and updates the row after a block request", async () => {
    render(<AdminUsersPage />);

    expect(await screen.findByText("candidate@example.com")).toBeTruthy();
    expect(api.listAdminUsers).toHaveBeenCalledWith(10, 0);
    expect(screen.getByText("Поточний адміністратор")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Заблокувати" }));

    await waitFor(() => {
      expect(api.updateAdminUserStatus).toHaveBeenCalledWith(
        candidate.id,
        { is_active: false },
      );
    });
    expect(await screen.findByRole("button", { name: "Розблокувати" })).toBeTruthy();
    expect(screen.getByText("Заблокований")).toBeTruthy();
  });

  it("navigates to the default stages admin page", async () => {
    render(<AdminUsersPage />);
    await screen.findByText("candidate@example.com");
    fireEvent.click(screen.getByRole("button", { name: "Стандартні етапи" }));
    expect(state.navigate).toHaveBeenCalledWith("/admin/default-stages");
  });
});
