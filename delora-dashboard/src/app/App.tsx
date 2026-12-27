import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { RouterProvider } from "react-router/dom";

import { TooltipProvider } from "../design/primitives/Tooltip";
import { createRouter } from "./router";
import { SessionEvents } from "./SessionEvents";

export function App({ queryClient }: { queryClient: QueryClient }) {
  return (
    <QueryClientProvider client={queryClient}>
      <SessionEvents>
        <TooltipProvider>
          <RouterProvider router={createRouter()} />
        </TooltipProvider>
      </SessionEvents>
    </QueryClientProvider>
  );
}
