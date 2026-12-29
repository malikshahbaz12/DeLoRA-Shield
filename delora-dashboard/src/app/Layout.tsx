import { useIsFetching } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router";

import { ROLE_LABEL, useMe } from "../api/account";
import { ShellNotice } from "../components/shell/ShellNotice";
import LoginPage from "../pages/LoginPage";
import SecondFactorPage from "../pages/SecondFactorPage";
import { useRouteAccess } from "./access";
import { ROUTES } from "./routes";
import { StartScreen } from "./StartScreen";

import { NavDrawer, SideNav } from "../components/shell/SideNav";
import { TopTelemetryBar } from "../components/shell/TopTelemetryBar";
import { ApiOfflineBanner } from "../components/shell/ApiOfflineBanner";
import { CommandLayer } from "../components/command/CommandLayer";
import { PageAnnouncer } from "../components/shell/PageAnnouncer";
import { readSetting, writeSetting } from "../lib/storage";
import { GridOverlay } from "./GridOverlay";
import { useLastViewedMemory } from "./lastViewed";
import { useScrollMemory } from "./useScrollMemory";
import { useShellRun } from "./useShellRun";

/**
 * AppShell: skip link, 48 px top bar, collapsible side nav (a drawer below 1024 px), page content
 * (max 1440, 24 px padding, 24 px between panels). The command layer adds the palette
 * (Ctrl/Cmd+K), shortcuts (?) and toasts; each page remembers its last view (I-26). In
 * development, Shift+G shows the 4 px grid.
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
  useScrollMemory();
  const [collapsed, setCollapsed] = useState(() => readSetting("nav.collapsed") === "1");
  const [navOpen, setNavOpen] = useState(false);
  const signedOut = me.data?.auth === "session" && me.data.user === null;
  if (signedOut) return <LoginPage expired={wasSignedIn} />;
  if (me.isPending) return <StartScreen />;
  if (me.data?.second_factor_required === true) return <SecondFactorPage />;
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
      <TopTelemetryBar
        navCollapsed={collapsed}
        onOpenNav={() => {
          setNavOpen(true);
        }}
      />
      <NavDrawer open={navOpen} onOpenChange={setNavOpen} />
      <div className="flex">
        <SideNav
          collapsed={collapsed}
          onToggle={() => {
            writeSetting("nav.collapsed", collapsed ? "0" : "1");
            setCollapsed(!collapsed);
          }}
        />
        <Main>
          <div className="mx-auto max-w-page space-y-5 px-4 pt-3 pb-10 lg:px-6">
            <ApiOfflineBanner />
            {permitted ? (
              <Outlet />
            ) : (
              <ShellNotice title={route.title} description={route.description}>
                {me.data?.auth === "session" && me.data.user ? (
                  <p>
                    This page is not available to your role ({ROLE_LABEL[me.data.user.role]}). An
                    Admin can change your role on the Users page.
                  </p>
                ) : (
                  <p>
                    This page is not available to your role: the console has accounts only in server
                    mode (DELORA_MODE=server).
                  </p>
                )}
              </ShellNotice>
            )}
          </div>
        </Main>
      </div>
      <PageAnnouncer />
      <CommandLayer />
      {import.meta.env.DEV && <GridOverlay />}
    </div>
  );
}

/**
 * The page's own area. A line under the top bar shows while its round loads: the round before it
 * stays on screen, at full contrast, and the delay keeps quick answers from showing the line at
 * all. Only the round on screen counts; the run picker loads rounds of other runs for its preview.
 */
function Main({ children }: { children: ReactNode }) {
  const { exp, round } = useShellRun();
  const loading =
    useIsFetching({
      queryKey: ["experiment", exp, "round", round],
      predicate: (q) => q.state.data === undefined,
    }) > 0;
  return (
    <main
      id="main"
      tabIndex={-1}
      aria-busy={loading}
      className="group/main min-w-0 flex-1 focus:outline-none"
    >
      <span
        aria-hidden
        className="pointer-events-none sticky top-0 z-20 -mb-px block h-px bg-ink opacity-0 transition-opacity group-aria-busy/main:opacity-100 group-aria-busy/main:delay-200 md:top-topbar"
      />
      {children}
    </main>
  );
}
