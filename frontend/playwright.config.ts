import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./browser",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: process.env.DASHBOARD_URL || "http://127.0.0.1:8000/app/",
    viewport: { width: 1440, height: 960 },
    channel: process.env.BROWSER_CHANNEL || undefined,
    headless: true,
  },
});
