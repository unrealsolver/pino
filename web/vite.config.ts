import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/media": "http://127.0.0.1:8765",
      "^/((en|lt)(/vilnius)?/?|vilnius/?|event/[^/?]+/?|sitemap\\.xml|robots\\.txt)?(\\?|$)":
        "http://127.0.0.1:8765"
    }
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts"
  }
});
