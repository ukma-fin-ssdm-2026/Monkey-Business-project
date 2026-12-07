import { test, expect } from "@playwright/test";
import { API, candidate, restoreSession } from "./helpers";

test("FR-006/FR-017: stage-specific overdue marker and persisted closed cards", async ({ page, request }) => {
  const user = await candidate(request);
  const path = `${API}/v1/boards/${user.boardId}/cards`;
  const ids: string[] = [];
  for (const stage of user.stages) {
    const response = await request.post(path, { headers: user.headers, data: {
      stage_id: stage.id, company: stage.name, position: "Engineer", deadline: "2020-01-01T00:00:00Z",
    } });
    expect(response.status()).toBe(201);
    ids.push((await response.json()).id);
  }
  await restoreSession(page, user);
  await page.goto("/board");
  await expect(page.locator(".card-item")).toHaveCount(4);
  await expect(page.locator(".card-item .overdue")).toHaveCount(2);
  for (const name of ["Скринінг", "Технічне інтерв'ю"]) {
    await expect(page.locator(".card-item").filter({ has: page.locator(".card-company", { hasText: name }) }).locator(".overdue")).toHaveCount(1);
  }
  for (const [index, status] of ["rejected", "offer_accepted"].entries()) {
    const name = user.stages[index].name;
    await page.locator(".card-item").filter({ has: page.locator(".card-company", { hasText: name }) }).click();
    await page.getByRole("combobox", { name: /Статус/ }).selectOption(status);
    await page.getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(page.locator(".modal-card")).toHaveCount(0);
    await expect(page.locator(".card-item")).toHaveCount(3 - index);
    const saved = await request.get(`${path}/${ids[index]}`, { headers: user.headers });
    expect(saved.status()).toBe(200);
    expect((await saved.json()).status).toBe(status);
  }
  await page.reload();
  await expect(page.locator(".card-item")).toHaveCount(2);
  const all = await request.get(`${path}?limit=100`, { headers: user.headers });
  expect(all.status()).toBe(200);
  expect((await all.json()).pagination.total).toBe(4);
});
