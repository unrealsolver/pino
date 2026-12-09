import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:5174";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL,
    viewport: { width: 1280, height: 800 },
    trace: "retain-on-failure"
  },
  webServer: {
    command: "bun run dev --port 5174 --strictPort",
    url: `${baseURL}/app`,
    env: { PINO_DEV_BACKEND_URL: process.env.PINO_DEV_BACKEND_URL ?? "https://pino.based.lt" }
  }
});
