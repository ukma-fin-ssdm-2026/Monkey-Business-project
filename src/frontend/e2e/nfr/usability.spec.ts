import { test, expect } from "@playwright/test";
import { API, PASSWORD, candidate, noHorizontalScroll, restoreSession } from "./helpers";

for (const width of [360, 768, 1280]) {
  test(`USAB-1: board, creation, card and mentors at ${width}px`, async ({ page, request }, info) => {
    const user = await candidate(request);
    await page.setViewportSize({ width, height: 800 });
    await restoreSession(page, user);
    await page.goto("/board");
    await expect(page.locator(".stage-column")).toHaveCount(4);
    await noHorizontalScroll(page);
    await page.locator(".add-card-button").first().click();
    await page.getByRole("textbox", { name: "Компанія", exact: true }).fill("LongCompany".repeat(16));
    await page.getByRole("textbox", { name: "Посада", exact: true }).fill("Engineer".repeat(20));
    await noHorizontalScroll(page);
    await page.getByRole("button", { name: "Додати", exact: true }).click();
    await expect(page.locator(".card-item")).toHaveCount(1);
    await noHorizontalScroll(page);
    if (width === 360) await page.screenshot({ path: info.outputPath("board-360.png"), fullPage: true });
    await page.locator(".card-item").click();
    await expect(page.locator(".modal-card")).toBeVisible();
    await noHorizontalScroll(page);
    if (width === 360) await page.screenshot({ path: info.outputPath("card-360.png"), fullPage: true });
    await page.locator(".modal-header .icon-button").click();
    await page.getByRole("button", { name: "Ментори", exact: true }).click();
    await expect(page.locator(".modal-card")).toBeVisible();
    await noHorizontalScroll(page);
  });
}

test("USAB-2: registration to first persisted, visible card under 60 seconds", async ({ page, request }, info) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/register");
  await expect(page.getByRole("button", { name: "Зареєструватися", exact: true })).toBeVisible();
  const start = performance.now();
  await page.getByLabel("Email", { exact: true }).fill(`first-${crypto.randomUUID()}@example.com`);
  await page.getByLabel("Пароль", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Зареєструватися", exact: true }).click();
  await page.locator(".add-card-button").first().click();
  await page.getByRole("textbox", { name: "Компанія", exact: true }).fill("First company");
  await page.getByRole("textbox", { name: "Посада", exact: true }).fill("Junior engineer");
  await page.getByRole("button", { name: "Додати", exact: true }).click();
  await expect(page.locator(".card-item")).toHaveCount(1);
  const elapsedMs = performance.now() - start;
  // Verify persistence independently of the optimistic UI.
  const stored = await page.evaluate(() => ({
    token: localStorage.getItem("tib.token"), user: JSON.parse(localStorage.getItem("tib.user")!),
  }));
  const boardId = await page.evaluate((id) => localStorage.getItem(`tib.board.${id}`), stored.user.id);
  const response = await request.get(`${API}/v1/boards/${boardId}/cards?status=active`, {
    headers: { Authorization: `Bearer ${stored.token}` },
  });
  expect(response.status()).toBe(200);
  expect((await response.json()).items).toHaveLength(1);
  await info.attach("first-card-time.json", {
    body: JSON.stringify({ elapsedMs, limitMs: 60_000, start: "registration form ready", end: "first saved card visible", method: "automated; excludes human reading/decision time" }, null, 2),
    contentType: "application/json",
  });
  expect(elapsedMs).toBeLessThan(60_000);
});
