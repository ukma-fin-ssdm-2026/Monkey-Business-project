/**
 * Інструмент: Claude Code
 * Застосування: Браузерна перевірка REL-2 — переміщення карток без мережі
 * лишаються на дошці, переживають перезавантаження сторінки (IndexedDB,
 * оболонка з кешу Service Worker) і потрапляють на сервер після відновлення
 * зв'язку. Потребує продакшн-збірки: Service Worker у dev-режимі не реєструється.
 * Верифікація: docs/validation/offline.md.
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { API, candidate, restoreSession } from "./helpers";

type User = Awaited<ReturnType<typeof candidate>>;

async function createCard(request: APIRequestContext, user: User, company: string, stage: number) {
  const response = await request.post(`${API}/v1/boards/${user.boardId}/cards`, {
    headers: user.headers,
    data: { stage_id: user.stages[stage].id, company, position: "Engineer" },
  });
  expect(response.status()).toBe(201);
  return (await response.json()).id as string;
}

async function stageOf(request: APIRequestContext, user: User, cardId: string) {
  const response = await request.get(`${API}/v1/boards/${user.boardId}/cards/${cardId}`, { headers: user.headers });
  expect(response.status()).toBe(200);
  return (await response.json()).stage_id as string;
}

const cardItem = (page: Page, company: string) =>
  page.locator(".card-item").filter({ has: page.locator(".card-company", { hasText: company }) });

async function moveRight(page: Page, company: string) {
  await cardItem(page, company).focus();
  await page.keyboard.press("Space");
  // Arrow keys are ignored until the lift animation finishes.
  await page.waitForTimeout(300);
  await page.keyboard.press("ArrowRight");
  await page.waitForTimeout(300);
  await page.keyboard.press("Space");
}

test("REL-2: moves made offline stay on the board and reach the server after reconnect", async ({ page, context, request }) => {
  const user = await candidate(request);
  const first = await createCard(request, user, "Offline One", 0);
  const second = await createCard(request, user, "Offline Two", 0);
  // The keyboard does not move a card into an empty column.
  await createCard(request, user, "Target", 1);
  const [from, to] = [user.stages[0].id, user.stages[1].id];

  await restoreSession(page, user);
  await page.goto("/board");
  await expect(page.locator(".card-item")).toHaveCount(3);
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);

  await context.setOffline(true);
  await moveRight(page, "Offline One");
  await expect(page.locator(".banner-offline")).toContainText("Зміни збережено локально (1)");
  await moveRight(page, "Offline Two");
  await expect(page.locator(".banner-offline")).toContainText("(2)");
  await expect(page.locator(".stage-column").nth(1).locator(".card-item")).toHaveCount(3);
  await expect(page.locator(".banner-error")).toHaveCount(0);
  // `request` bypasses the offline browser context: the server has not seen the moves yet.
  expect(await stageOf(request, user, first)).toBe(from);
  expect(await stageOf(request, user, second)).toBe(from);

  // The app shell comes from the Service Worker cache and the queue from IndexedDB.
  await page.reload();
  await expect(page.getByRole("heading", { name: "Tech Interview Board" })).toBeVisible();
  await expect(page.locator(".banner-offline")).toContainText("(2)");

  await context.setOffline(false);
  await expect.poll(() => stageOf(request, user, first), { timeout: 30_000 }).toBe(to);
  await expect.poll(() => stageOf(request, user, second)).toBe(to);
  await expect(page.locator(".banner-offline")).toHaveCount(0);
  await expect(page.locator(".stage-column").nth(1).locator(".card-item")).toHaveCount(3);
});
