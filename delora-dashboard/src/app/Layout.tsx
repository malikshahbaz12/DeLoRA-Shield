import { useIsFetching } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { useState } from "react";
import { Navigate, Outlet, useLocation } from "react-router";

import { useMe } from "../api/account";
import { EmptyState } from "../components/shared/EmptyState";
import LoginPage from "../pages/LoginPage";
import { useRouteAccess } from "./access";
import { ROUTES } from "./routes";

import { SideNav } from "../components/shell/SideNav";
import { TopTelemetryBar } from "../components/shell/TopTelemetryBar";
import { ApiOfflineBanner } from "../components/shell/ApiOfflineBanner";
import { CommandLayer } from "../components/command/CommandLayer";
import { GridOverlay } from "./GridOverlay";
import { useLastViewedMemory } from "./lastViewed";

/**
 * AppShell: skip link, 48 px top bar, collapsible side nav, page content (max 1440, 24 px padding,
 * 24 px between panels). The command layer adds the palette (Ctrl/Cmd+K), shortcuts (?) and
 * toasts; each page remembers its last view (I-26). In development, Shift+G shows the 4 px grid.
 *
 * Server mode (I-33): nobody signed in shows the sign-in page instead of the console; a page the
 * role may not open shows a notice instead of the page.
 */
export function Layout() {
  const me = useMe();
  const { pathname } = useLocation();
  const allowed = useRouteAccess();
  const [wasSignedIn, setWasSignedIn] = useState(false);
  const signedIn = me.data?.user !== null && me.data?.user !== undefined;
  // Remembered so the sign-in page can say the session ended (adjusting state during render).
  if (signedIn && !wasSignedIn) setWasSignedIn(true);
  const restore = useLastViewedMemory();
  const loadingRound =
    useIsFetching({
      predicate: (q) => q.queryKey[2] === "round" && q.state.data === undefined,
    }) > 0;
  const signedOut = me.data?.auth === "session" && me.data.user === null;
  if (signedOut) return <LoginPage expired={wasSignedIn} />;
  if (me.isPending) return <div className="min-h-screen bg-canvas" aria-busy="true" />;
  if (restore !== null) return <Navigate replace to={restore} />;
  const route = ROUTES.find((r) => r.path === pathname);
  const permitted = route === undefined || allowed(route);
  return (
    <div className="min-h-screen bg-canvas">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-sm focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <TopTelemetryBar />
      <div className="flex">
        <SideNav />
        <main
          id="main"
          tabIndex={-1}
          aria-busy={loadingRound}
          className="group/main min-w-0 flex-1 focus:outline-none"
        >
          {/* A line under the top bar while a round loads: the round before it stays on screen, at
              full contrast. The delay keeps quick answers from showing it at all. */}
          <span
            aria-hidden
            className="pointer-events-none sticky top-topbar z-20 -mb-0.5 block h-0.5 bg-ink opacity-0 transition-opacity group-aria-busy/main:opacity-100 group-aria-busy/main:delay-200"
          />
          <div className="mx-auto max-w-page space-y-6 p-6">
            <ApiOfflineBanner />
            {permitted ? (
              <Outlet />
            ) : (
              <EmptyState
                icon={Lock}
                message="This page is not available to your role. An Admin can change your role on the Users page."
              />
            )}
          </div>
        </main>
      </div>
      <CommandLayer />
      {import.meta.env.DEV && <GridOverlay />}
    </div>
  );
}
