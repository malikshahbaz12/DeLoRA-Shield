import type { ReactNode } from "react";

import { useMe } from "../api/account";
import { EventsProvider } from "./EventsProvider";

/** The live events socket opens once /auth/me has answered and someone may read events. */
export function SessionEvents({ children }: { children: ReactNode }) {
  const me = useMe();
  const signedOut = me.data?.auth === "session" && me.data.user === null;
  const notYet = me.data?.second_factor_required === true; // the API refuses everything until then
  return (
    <EventsProvider enabled={!me.isPending && !signedOut && !notYet}>{children}</EventsProvider>
  );
}
