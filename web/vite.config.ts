import react from "@vitejs/plugin-react";
import { configDefaults, defineConfig } from "vitest/config";

const backend = process.env.PINO_DEV_BACKEND_URL ? {
  target: process.env.PINO_DEV_BACKEND_URL,
  changeOrigin: true
} : "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": backend,
      "/media": backend,
      "^/((en|lt)(/vilnius)?/?|vilnius/?|event/[^/?]+/?|sitemap\\.xml|robots\\.txt)?(\\?|$)":
        backend
    }
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts",
    exclude: [...configDefaults.exclude, "e2e/**"]
  }
});
