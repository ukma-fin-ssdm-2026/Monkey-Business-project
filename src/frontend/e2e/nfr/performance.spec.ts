import { test, expect } from "@playwright/test";
import { API, candidate, percentile95, restoreSession } from "./helpers";

test("PERF-1/PERF-2: 100-card board during 20 concurrent CRUD sessions", async ({ page, request }, info) => {
  // New accounts only. Run against a disposable database: no existing user data is touched.
  const users = [];
  for (let i = 0; i < 20; i++) users.push(await candidate(request));
  await Promise.all(users.map(async (user) => {
    // Sequential writes on each board preserve the API's ordering contract.
    for (let i = 0; i < 100; i++) {
      const response = await fetch(`${API}/v1/boards/${user.boardId}/cards`, {
        method: "POST", headers: { ...user.headers, "Content-Type": "application/json" },
        body: JSON.stringify({ stage_id: user.stages[i % 4].id, company: `NFR baseline ${i}`, position: "Engineer" }),
        signal: AbortSignal.timeout(10_000),
      });
      await response.text();
      expect(response.status).toBe(201);
    }
  }));
  await restoreSession(page, users[0]);
  // Warm up the browser module cache and database pool before measuring steady state.
  await page.goto("/board");
  const baseline = page.locator(".card-item").filter({ hasText: "NFR baseline" });
  await expect(baseline).toHaveCount(100);

  const samples: Record<string, number[]> = { create: [], read: [], update: [], delete: [] };
  const errors: string[] = [];
  let stop = false;
  let activeWorkers = 0;
  const boardLoads: number[] = [];
  const workerCounts: number[] = [];

  async function timed(operation: string, method: string, path: string, headers: Record<string, string>, expected: number, data?: object) {
    const start = performance.now();
    // Native HTTP client keeps load generation outside Playwright's browser protocol.
    const response = await fetch(`${API}${path}`, {
      method, headers: { ...headers, "Content-Type": "application/json" },
      body: data ? JSON.stringify(data) : undefined, signal: AbortSignal.timeout(10_000),
    });
    const body = await response.text();
    samples[operation].push(performance.now() - start);
    if (response.status !== expected) {
      errors.push(`${method} ${response.status}`);
      throw new Error(`${method}: expected ${expected}, received ${response.status}`);
    }
    return expected === 204 ? null : JSON.parse(body);
  }

  const workload = Promise.allSettled(users.map(async (user) => {
    const path = `/v1/boards/${user.boardId}/cards`;
    activeWorkers++;
    try {
      // Each of 20 users remains active throughout all browser samples; >=10 cycles/user.
      for (let cycle = 0; !stop || cycle < 10; cycle++) {
        const created = await timed("create", "POST", path, user.headers, 201,
          { stage_id: user.stages[0].id, company: "NFR churn", position: "Engineer" });
        await timed("read", "GET", `${path}/${created.id}`, user.headers, 200);
        const updated = await timed("update", "PATCH", `${path}/${created.id}`, user.headers, 200, { position: "Senior engineer" });
        if (updated.position !== "Senior engineer") throw new Error("Update was not persisted");
        await timed("delete", "DELETE", `${path}/${created.id}`, user.headers, 204);
      }
    } finally {
      activeWorkers--;
    }
  }));

  try {
    for (let sample = 0; sample < 10; sample++) {
      workerCounts.push(activeWorkers);
      const start = performance.now();
      await page.reload();
      await expect(baseline).toHaveCount(100);
      // Include a paint after React commits all cards, rather than only HTTP completion.
      await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      boardLoads.push(performance.now() - start);
    }
  } finally {
    stop = true;
    const outcomes = await workload;
    for (const outcome of outcomes) if (outcome.status === "rejected") errors.push(String(outcome.reason));
    const report = {
      users: 20, cardsPerBoard: 100, transientCardsPerBoard: "up to 1 during CRUD",
      boardLoadsMs: boardLoads, activeUsersAtBoardLoad: workerCounts,
      crud: Object.fromEntries(Object.entries(samples).map(([name, values]) => [name, {
        count: values.length, p95Ms: percentile95(values), maxMs: Math.max(...values), samplesMs: values,
      }])),
      errors, limits: { boardMs: 1000, crudP95Ms: 200 },
      measurement: "HTTP round trip including response body; browser reload through 100 rendered cards and two animation frames; warm cache; no mocks",
    };
    await info.attach("performance.json", { body: JSON.stringify(report, null, 2), contentType: "application/json" });
  }
  expect(errors).toEqual([]);
  expect(workerCounts).toEqual(Array(10).fill(20));
  expect.soft(Math.max(...boardLoads), "PERF-1: each full board load <= 1 second").toBeLessThanOrEqual(1000);
  for (const [operation, values] of Object.entries(samples)) {
    expect(values.length).toBeGreaterThanOrEqual(200);
    expect.soft(percentile95(values), `PERF-2: ${operation} p95 <= 200ms`).toBeLessThanOrEqual(200);
  }
});
