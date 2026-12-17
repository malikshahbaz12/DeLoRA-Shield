import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";

import "../api/register";
import { sessionCaches } from "../app/queryClient";
import { routeObjects } from "../app/router";
import { TooltipProvider } from "../design/primitives/Tooltip";

export function testQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    ...sessionCaches(() => client),
    defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } },
  });
  return client;
}

export function renderWithClient(ui: ReactNode, client = testQueryClient()) {
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <TooltipProvider>{ui}</TooltipProvider>
      </QueryClientProvider>,
    ),
  };
}

/** Render the real route tree at a URL, as the app does, with a fresh query cache. */
export function renderRoute(url: string, client = testQueryClient()) {
  const router = createMemoryRouter(routeObjects, { initialEntries: [url] });
  return {
    client,
    router,
    ...render(
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </QueryClientProvider>,
    ),
  };
}
