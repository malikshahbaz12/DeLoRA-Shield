/**
 * Side navigation: 224 px with icon + label, collapsible to 56 px icons-only; the state is
 * remembered (localStorage, wrapped). The active item uses the accent. Links keep ?exp=&round=
 * and return to each page's last viewed client or job (app/lastViewed.ts).
 */
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useState } from "react";
import { NavLink, useLocation } from "react-router";

import { useRouteAccess } from "../../app/access";
import { ROUTES } from "../../app/routes";
import { searchFor } from "../../app/lastViewed";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { readSetting, writeSetting } from "../../lib/storage";

export function SideNav() {
  const [collapsed, setCollapsed] = useState(() => readSetting("nav.collapsed") === "1");
  const { search } = useLocation();
  const toggle = () => {
    writeSetting("nav.collapsed", collapsed ? "0" : "1");
    setCollapsed(!collapsed);
  };
  const allowed = useRouteAccess();
  return (
    <nav
      aria-label="Main"
      className={cn(
        "sticky top-12 flex h-[calc(100vh-48px)] shrink-0 flex-col border-r border-border bg-surface",
        collapsed ? "w-nav-collapsed" : "w-nav",
      )}
    >
      <ul className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {ROUTES.filter(allowed).map((route) => {
          const Icon = route.icon;
          const link = (
            <NavLink
              to={{ pathname: route.path, search: searchFor(route.path, search) }}
              end={route.path === "/"}
              aria-label={collapsed ? route.title : undefined}
              className={({ isActive }) =>
                cn(
                  "flex h-9 items-center gap-3 rounded-sm px-3 text-base no-underline",
                  isActive
                    ? "bg-surface-sunken font-medium text-accent shadow-[inset_2px_0_0_var(--ds-accent)]"
                    : "text-ink hover:bg-surface-sunken",
                )
              }
            >
              <Icon aria-hidden className="size-5 shrink-0" />
              {!collapsed && <span className="truncate">{route.title}</span>}
            </NavLink>
          );
          return (
            <li key={route.path}>
              {collapsed ? (
                <Tooltip content={route.title} side="right">
                  {link}
                </Tooltip>
              ) : (
                link
              )}
            </li>
          );
        })}
      </ul>
      <div className="border-t border-border p-2">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          className="flex h-9 w-full items-center gap-3 rounded-sm px-3 text-sm text-ink-muted hover:bg-surface-sunken hover:text-ink"
        >
          {collapsed ? (
            <PanelLeftOpen aria-hidden className="size-5" />
          ) : (
            <PanelLeftClose aria-hidden className="size-5" />
          )}
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </nav>
  );
}
