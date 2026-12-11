import { Outlet } from "react-router";

import { SideNav } from "../components/shell/SideNav";
import { TopTelemetryBar } from "../components/shell/TopTelemetryBar";
import { ApiOfflineBanner } from "../components/shell/ApiOfflineBanner";

/** AppShell: skip link, 48 px top bar, collapsible side nav, page content (max 1440, 24 px padding). */
export function Layout() {
  return (
    <div className="min-h-screen bg-bg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-sm focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <TopTelemetryBar />
      <div className="flex">
        <SideNav />
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 focus:outline-none">
          <div className="mx-auto max-w-page space-y-4 p-6">
            <ApiOfflineBanner />
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
