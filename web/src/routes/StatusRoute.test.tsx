import { QueryClient } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { AppProviders, AppRoutes } from "../App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the running version on /status even when stats are unavailable", async () => {
  let version = "v1.2.3";
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/version") return Response.json({ version });
    if (url.startsWith("/api/stats?")) {
      return Response.json({ detail: "Stats are unavailable" }, { status: 503 });
    }
    throw new Error(`Unexpected request to ${url}`);
  }));
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn()
  }));
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

  render(
    <AppProviders queryClient={queryClient}>
      <MemoryRouter initialEntries={["/status"]}>
        <AppRoutes />
      </MemoryRouter>
    </AppProviders>
  );

  expect(await screen.findByText("Data status unavailable")).toBeInTheDocument();
  expect(await screen.findByText("Version v1.2.3")).toBeVisible();

  version = "v1.2.4";
  fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByText("Version v1.2.4")).toBeVisible();
});
