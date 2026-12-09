import { MantineProvider } from "@mantine/core";
import { DatesProvider } from "@mantine/dates";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { ChangelogRoute } from "./routes/ChangelogRoute";
import { CityRoute } from "./routes/CityRoute";
import { EventDetailRoute } from "./routes/EventDetailRoute";
import { StatusRoute } from "./routes/StatusRoute";
import { theme } from "./theme";

export function AppRoutes() {
  return (
    <Routes>
      {/* Explicit system route wins over the wildcard city handler. */}
      <Route path="/status" element={<StatusRoute />} />
      <Route path="/changelog" element={<ChangelogRoute />} />
      <Route path="/app/event/:eventId" element={<EventDetailRoute />} />
      <Route path="*" element={<CityRoute />} />
    </Routes>
  );
}

export function AppProviders({
  queryClient,
  children
}: {
  queryClient: QueryClient;
  children: React.ReactNode;
}) {
  return (
    <QueryClientProvider client={queryClient}>
      <MantineProvider theme={theme} forceColorScheme="light">
        <DatesProvider settings={{ locale: "en", firstDayOfWeek: 1, weekendDays: [0, 6] }}>
          {children}
        </DatesProvider>
      </MantineProvider>
    </QueryClientProvider>
  );
}

export function App({ queryClient }: { queryClient: QueryClient }) {
  return (
    <AppProviders queryClient={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AppProviders>
  );
}
