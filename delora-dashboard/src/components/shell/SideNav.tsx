/**
 * The navigation: the pages by the job they serve (ROUTE_GROUPS), 224 px with icon and name, or
 * 56 px with the icons alone; the frame remembers which. On a window narrower than 1024 px it
 * opens as a drawer from the top bar instead, so the page keeps the width. The active item uses
 * the accent. Links keep ?exp=&round= and return to each page's last viewed client or job
 * (app/lastViewed.ts); a page's own keys (g c) show while its link is pointed at.
 */
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useId } from "react";
import { NavLink, useMatch } from "react-router";

import { useRouteAccess } from "../../app/access";
import { ROUTE_GROUPS, ROUTES, type RouteSpec } from "../../app/routes";
import { searchFor } from "../../app/lastViewed";
import { shortcutTable, singleKeyShortcutsEnabled } from "../../app/shortcuts";
import { useShellRun } from "../../app/useShellRun";
import { Drawer } from "../../design/primitives/Drawer";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";

/** The keys that open a page from anywhere: "/clients" -> g c. */
const KEYS = new Map(
  shortcutTable(true).flatMap((s) => (s.action.type === "go" ? [[s.action.path, s.keys]] : [])),
);

function NavItem({
  route,
  collapsed,
  search,
  onChoose,
}: {
  route: RouteSpec;
  collapsed: boolean;
  search: string;
  onChoose?: () => void;
}) {
  const Icon = route.icon;
  // Not NavLink's own function: a tooltip joins class names as text and would lose it.
  const here = useMatch({ path: route.path, end: route.path === "/" }) !== null;
  const keys = singleKeyShortcutsEnabled() ? KEYS.get(route.path) : undefined;
  const link = (
    <NavLink
      to={{ pathname: route.path, search: searchFor(route.path, search) }}
      end={route.path === "/"}
      aria-label={collapsed ? route.title : undefined}
      onClick={onChoose}
      className={cn(
        "group flex h-8 items-center gap-3 rounded-sm text-base no-underline",
        collapsed ? "justify-center" : "px-3",
        here
          ? "bg-surface-sunken font-medium text-accent shadow-[inset_2px_0_0_var(--ds-accent)]"
          : "text-ink hover:bg-surface-sunken",
      )}
    >
      <Icon aria-hidden className="size-5 shrink-0" />
      {!collapsed && <span className="truncate">{route.title}</span>}
      {!collapsed && keys !== undefined && (
        <span
          aria-hidden
          className="ml-auto hidden gap-1 group-hover:flex group-focus-visible:flex"
        >
          {keys.map((k) => (
            <kbd
              key={k}
              className="rounded-sm border border-border-strong bg-surface px-1 text-xs font-normal text-ink-muted"
            >
              {k}
            </kbd>
          ))}
        </span>
      )}
    </NavLink>
  );
  return collapsed ? (
    <Tooltip content={route.title} side="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}

function NavGroups({
  collapsed = false,
  onChoose,
}: {
  collapsed?: boolean;
  onChoose?: () => void;
}) {
  const { search } = useShellRun();
  const allowed = useRouteAccess();
  const id = useId();
  const groups = ROUTE_GROUPS.map((group) => ({
    group,
    routes: ROUTES.filter((r) => r.group === group && allowed(r)),
  })).filter((g) => g.routes.length > 0);
  return (
    <div className={cn("p-2", collapsed ? "divide-y divide-border" : "space-y-3")}>
      {groups.map(({ group, routes }) => (
        <div key={group} className={cn(collapsed && "py-2 first:pt-0")}>
          <p
            id={`${id}${group}`}
            className={cn(collapsed ? "sr-only" : "px-3 pt-1 pb-1 text-xs text-ink-muted")}
          >
            {group}
          </p>
          <ul aria-labelledby={`${id}${group}`} className="space-y-0.5">
            {routes.map((route) => (
              <li key={route.path}>
                <NavItem
                  route={route}
                  collapsed={collapsed}
                  search={search}
                  {...(onChoose !== undefined ? { onChoose } : {})}
                />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function SideNav({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  return (
    <nav
      aria-label="Main"
      className={cn(
        "sticky top-topbar flex h-[calc(100vh-var(--spacing-topbar))] shrink-0 flex-col border-r border-border bg-surface max-lg:hidden",
        collapsed ? "w-nav-collapsed" : "w-nav",
      )}
    >
      <div className="flex-1 overflow-y-auto">
        <NavGroups collapsed={collapsed} />
      </div>
      <div className="border-t border-border p-2">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          className={cn(
            "flex h-8 w-full items-center gap-3 rounded-sm text-sm text-ink-muted hover:bg-surface-sunken hover:text-ink",
            collapsed ? "justify-center" : "px-3",
          )}
        >
          <ToggleIcon aria-hidden className="size-5" />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </nav>
  );
}

/** The same navigation on a narrow window. */
export function NavDrawer({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Drawer
      side="left"
      open={open}
      onOpenChange={onOpenChange}
      title="Navigation"
      description="Every page of the console"
    >
      <nav aria-label="Main">
        <NavGroups
          onChoose={() => {
            onOpenChange(false);
          }}
        />
      </nav>
    </Drawer>
  );
}
