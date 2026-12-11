import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { RouterProvider } from "react-router/dom";

import { TooltipProvider } from "../design/primitives/Tooltip";
import { EventsProvider } from "./EventsProvider";
import { createRouter } from "./router";

export function App({ queryClient }: { queryClient: QueryClient }) {
  return (
    <QueryClientProvider client={queryClient}>
      <EventsProvider>
        <TooltipProvider>
          <RouterProvider router={createRouter()} />
        </TooltipProvider>
      </EventsProvider>
    </QueryClientProvider>
  );
}
