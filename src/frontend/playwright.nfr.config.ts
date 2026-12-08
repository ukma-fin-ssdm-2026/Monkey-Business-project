import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e/nfr",
  workers: 1,
  retries: 0,
  timeout: 180_000,
  expect: { timeout: 10_000 },
  outputDir: "../../tmp/nfr-results",
  reporter: [["list"], ["json", { outputFile: "../../tmp/nfr-results/results.json" }]],
  use: {
    baseURL: process.env.NFR_UI_URL ?? "http://127.0.0.1:4173",
    channel: process.env.NFR_BROWSER_CHANNEL || undefined,
    // Для систем, де браузер стоїть поза стандартними шляхами (наприклад, NixOS).
    launchOptions: process.env.NFR_BROWSER_PATH ? { executablePath: process.env.NFR_BROWSER_PATH } : undefined,
    viewport: { width: 1280, height: 900 },
    actionTimeout: 10_000,
    navigationTimeout: 15_000,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: process.env.NFR_UI_URL ? undefined : {
    command: "npm run preview -- --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: false,
  },
});
