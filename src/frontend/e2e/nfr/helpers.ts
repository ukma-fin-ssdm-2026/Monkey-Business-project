import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

export const API = process.env.NFR_API_URL ?? "http://127.0.0.1:3000";
export const PASSWORD = "Nfr-test-password-2026"; // pragma: allowlist secret

export async function candidate(request: APIRequestContext) {
  const email = `nfr-${randomUUID()}@example.com`;
  const response = await request.post(`${API}/v1/auth/register`, {
    data: { email, password: PASSWORD, role: "candidate" },
  });
  expect(response.status()).toBe(201);
  const session = await response.json();
  const headers = { Authorization: `Bearer ${session.access_token}` };
  const boardsResponse = await request.get(`${API}/v1/boards`, { headers });
  expect(boardsResponse.status()).toBe(200);
  const board = (await boardsResponse.json())[0];
  const stagesResponse = await request.get(`${API}/v1/boards/${board.id}/stages`, { headers });
  expect(stagesResponse.status()).toBe(200);
  const stages = await stagesResponse.json();
  return { session, email, headers, boardId: board.id as string, stages };
}

export async function restoreSession(page: Page, user: Awaited<ReturnType<typeof candidate>>) {
  await page.addInitScript(({ session, boardId }) => {
    localStorage.setItem("tib.token", session.access_token);
    localStorage.setItem("tib.user", JSON.stringify(session.user));
    localStorage.setItem(`tib.board.${session.user.id}`, boardId);
  }, user);
}

export async function noHorizontalScroll(page: Page) {
  const widths = await page.evaluate(() => ({
    viewport: innerWidth,
    document: document.documentElement.scrollWidth,
    overflowing: [...document.querySelectorAll<HTMLElement>(".board-columns, .stage-column, .modal-card, .modal-overlay")]
      .filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.className),
  }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  expect(widths.overflowing).toEqual([]);
}

export function percentile95(samples: number[]) {
  const sorted = [...samples].sort((a, b) => a - b);
  return sorted[Math.ceil(sorted.length * 0.95) - 1];
}
