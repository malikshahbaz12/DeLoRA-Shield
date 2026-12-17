import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { RouterProvider } from "react-router/dom";

import { useMe } from "../api/account";
import { TooltipProvider } from "../design/primitives/Tooltip";
import { EventsProvider } from "./EventsProvider";
import { createRouter } from "./router";

/** The live events socket opens once /auth/me has answered and someone may read events. */
function SessionEvents({ children }: { children: ReactNode }) {
  const me = useMe();
  const signedOut = me.data?.auth === "session" && me.data.user === null;
  return <EventsProvider enabled={!me.isPending && !signedOut}>{children}</EventsProvider>;
}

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
